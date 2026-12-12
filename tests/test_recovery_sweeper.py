"""closegate_engine.workers.recovery_sweeper — integration tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from closegate_engine.domain.models import ActorKind
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import ActorRepo
from closegate_engine.workers.recovery_sweeper import (
    RECOVERED_EVENT_TYPE,
    SWEEPER_ACTOR_ID,
    RecoverySweeper,
)
from closegate_policy.clock import fake_now
from closegate_policy.locks import acquire


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)
    finally:
        cx.close()
    return db


def _seed_lock(
    db_path: Path, *, key: str, acquired_at: datetime, holder_id: str | None = None
) -> None:
    cx = dbmod.connect(db_path)
    try:
        cx.execute(
            "INSERT INTO advisory_locks(key, acquired_at_utc, holder_id) VALUES (?, ?, ?)",
            (key, acquired_at.isoformat(), holder_id),
        )
    finally:
        cx.close()


def _audit_rows(db_path: Path, *, event_type: str) -> list[dict]:
    cx = dbmod.connect(db_path)
    try:
        rows = cx.execute(
            "SELECT * FROM audit_events WHERE event_type = ? ORDER BY id",
            (event_type,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        cx.close()


def _lock_count(db_path: Path) -> int:
    cx = dbmod.connect(db_path)
    try:
        return cx.execute("SELECT COUNT(*) FROM advisory_locks").fetchone()[0]
    finally:
        cx.close()


def test_sweeper_recovers_stale_lock(db_path):
    stale_ago = datetime.now(UTC) - timedelta(hours=2)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=stale_ago, holder_id="engine:v1")

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts = sweeper.run()

    assert counts.scanned == 1
    assert counts.recovered == 1
    assert _lock_count(db_path) == 0

    rows = _audit_rows(db_path, event_type=RECOVERED_EVENT_TYPE)
    assert len(rows) == 1
    assert rows[0]["actor_id"] == SWEEPER_ACTOR_ID
    payload = json.loads(rows[0]["payload_json"])
    assert payload["lock_key"] == "recon:2026-04:us-parent"
    assert payload["holder_id"] == "engine:v1"
    assert payload["age_seconds"] >= 3600


def test_sweeper_skips_fresh_lock(db_path):
    fresh_ago = datetime.now(UTC) - timedelta(minutes=5)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=fresh_ago, holder_id="engine:v1")

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts = sweeper.run()

    assert counts.scanned == 0
    assert counts.recovered == 0
    assert _lock_count(db_path) == 1
    assert _audit_rows(db_path, event_type=RECOVERED_EVENT_TYPE) == []


def test_sweeper_idempotent(db_path):
    stale_ago = datetime.now(UTC) - timedelta(hours=2)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=stale_ago)

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts1 = sweeper.run()
    counts2 = sweeper.run()

    assert counts1.recovered == 1
    assert counts2.recovered == 0
    assert counts2.scanned == 0
    assert len(_audit_rows(db_path, event_type=RECOVERED_EVENT_TYPE)) == 1


def test_sweeper_handles_no_locks(db_path):
    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts = sweeper.run()

    assert counts.scanned == 0
    assert counts.recovered == 0


def test_sweeper_provisions_sweeper_actor(db_path):
    stale_ago = datetime.now(UTC) - timedelta(hours=2)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=stale_ago)

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    sweeper.run()

    cx = dbmod.connect(db_path)
    try:
        actor = ActorRepo.get(cx, SWEEPER_ACTOR_ID)
    finally:
        cx.close()
    assert actor is not None
    assert actor.kind == ActorKind.ENGINE


def test_sweeper_with_outbox_event_type_queues_event(db_path):
    stale_ago = datetime.now(UTC) - timedelta(hours=2)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=stale_ago, holder_id="engine:v1")

    sweeper = RecoverySweeper(
        db_path=db_path,
        stale_threshold_seconds=3600,
        outbox_event_type="workflow.recovered.slack",
    )
    sweeper.run()

    cx = dbmod.connect(db_path)
    try:
        rows = cx.execute("SELECT event_type, payload FROM outbox").fetchall()
    finally:
        cx.close()

    assert len(rows) == 1
    assert rows[0]["event_type"] == "workflow.recovered.slack"
    payload = json.loads(rows[0]["payload"])
    assert payload["lock_key"] == "recon:2026-04:us-parent"


def test_sweeper_uses_clock_module(db_path):
    """Sweeper reads time via gate_now_utc(); fake_now() shifts it forward."""
    # Lock acquired "now"; pretend it's 2 hours later so it's stale.
    now = datetime.now(UTC)
    _seed_lock(db_path, key="recon:2026-04:us-parent", acquired_at=now)

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)

    with fake_now(now + timedelta(hours=2)):
        counts = sweeper.run()

    assert counts.recovered == 1
    assert _lock_count(db_path) == 0


def test_sweeper_recovers_multiple_locks_in_one_run(db_path):
    stale1 = datetime.now(UTC) - timedelta(hours=2)
    stale2 = datetime.now(UTC) - timedelta(hours=3)
    fresh = datetime.now(UTC) - timedelta(minutes=5)
    _seed_lock(db_path, key="k1", acquired_at=stale1)
    _seed_lock(db_path, key="k2", acquired_at=stale2)
    _seed_lock(db_path, key="k3", acquired_at=fresh)

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts = sweeper.run()

    assert counts.scanned == 2
    assert counts.recovered == 2
    # The fresh lock survives.
    cx = dbmod.connect(db_path)
    try:
        remaining = {r["key"] for r in cx.execute("SELECT key FROM advisory_locks")}
    finally:
        cx.close()
    assert remaining == {"k3"}


def test_acquire_then_sweep_releases(db_path):
    """End-to-end: acquire via the real API, sweep at a later time, lock gone."""
    cx = dbmod.connect(db_path)
    try:
        with fake_now(datetime.now(UTC) - timedelta(hours=2)):
            assert acquire(cx, "k", holder_id="engine:v1")
    finally:
        cx.close()

    sweeper = RecoverySweeper(db_path=db_path, stale_threshold_seconds=3600)
    counts = sweeper.run()
    assert counts.recovered == 1
    assert _lock_count(db_path) == 0
