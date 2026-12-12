"""closegate_engine.workers.outbox — OutboxWorker drain + retry + dead-letter.

These tests run against the engine's full schema (recon.db) so the outbox
table + closegate_engine.store.db connection helpers are exercised.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from closegate_engine.config import EngineSettings
from closegate_engine.store import db as dbmod
from closegate_engine.workers.outbox import (
    DispatcherFailed,
    OutboxRepo,
    OutboxWorker,
)
from closegate_policy.txn import atomic


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    """Fresh engine DB per test, including the M0.4 outbox + idempotency tables."""
    db = tmp_path / "test.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)  # populate the schema (caller-applied)
    finally:
        cx.close()
    return db


@pytest.fixture
def settings(db_path: Path) -> EngineSettings:
    return EngineSettings(db_path=db_path, seed_dir=Path("./seed"))


def _seed_outbox(db_path: Path, *, n: int) -> list[str]:
    """Insert N pending outbox events; return their IDs."""
    cx = dbmod.connect(db_path)
    ids: list[str] = []
    try:
        with atomic(cx) as txn:
            for i in range(n):
                txn.add_outbox("test.event", {"i": i})
        ids = [r[0] for r in cx.execute("SELECT id FROM outbox").fetchall()]
    finally:
        cx.close()
    return ids


# --- OutboxRepo --------------------------------------------------------------


def test_repo_list_pending_returns_inserted_rows(db_path):
    _seed_outbox(db_path, n=3)
    cx = dbmod.connect(db_path)
    try:
        rows = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert len(rows) == 3
    assert all(r.status == "PENDING" for r in rows)


def test_repo_mark_processed_transitions_status(db_path):
    ids = _seed_outbox(db_path, n=1)
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            OutboxRepo.mark_processed(cx, ids[0])
        rows = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert len(rows) == 0  # PROCESSED rows aren't in PENDING list


def test_repo_mark_failed_below_threshold_increments_attempts(db_path):
    ids = _seed_outbox(db_path, n=1)
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            is_dead = OutboxRepo.mark_failed(cx, ids[0], "boom", max_attempts=5)
        rows = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert is_dead is False
    assert len(rows) == 1
    assert rows[0].attempts == 1
    assert "boom" in rows[0].last_error


def test_repo_mark_failed_at_threshold_dead_letters(db_path):
    ids = _seed_outbox(db_path, n=1)
    cx = dbmod.connect(db_path)
    try:
        # Three failures with max_attempts=3 → dead-letter on the 3rd
        for i in range(3):
            with dbmod.tx(cx):
                is_dead = OutboxRepo.mark_failed(
                    cx,
                    ids[0],
                    f"err-{i}",
                    max_attempts=3,
                )
        dead = OutboxRepo.list_dead_letter(cx)
        pending = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert is_dead is True
    assert len(dead) == 1
    assert len(pending) == 0


# --- OutboxWorker ------------------------------------------------------------


def test_worker_drain_processes_all_pending(db_path):
    _seed_outbox(db_path, n=4)

    received: list[tuple[str, dict]] = []

    def dispatch(event_type: str, payload: dict) -> None:
        received.append((event_type, payload))

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=dispatch,
        max_attempts=3,
        backoff_base_seconds=0.0,  # no backoff in test
    )
    counts = worker.drain()
    assert counts == {"processed": 4, "failed": 0, "dead_letter": 0}
    assert len(received) == 4


def test_worker_drain_retries_on_failure(db_path):
    _seed_outbox(db_path, n=1)

    attempts: list[int] = []

    def dispatch(event_type: str, payload: dict) -> None:
        attempts.append(payload["i"])
        raise DispatcherFailed("recoverable")

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=dispatch,
        max_attempts=3,
        backoff_base_seconds=0.0,
    )
    counts = worker.drain()
    assert counts == {"processed": 0, "failed": 1, "dead_letter": 0}

    cx = dbmod.connect(db_path)
    try:
        rows = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert len(rows) == 1
    assert rows[0].attempts == 1
    assert "recoverable" in rows[0].last_error


def test_worker_drain_dead_letters_after_max_attempts(db_path):
    _seed_outbox(db_path, n=1)

    def always_fail(event_type: str, payload: dict) -> None:
        raise RuntimeError("permanent failure")

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=always_fail,
        max_attempts=2,
        backoff_base_seconds=0.0,
    )

    # First drain: 1 attempt fails, status remains PENDING
    counts1 = worker.drain()
    assert counts1["failed"] == 1
    assert counts1["dead_letter"] == 0

    # Second drain: 2nd attempt fails, transitions to DEAD_LETTER
    counts2 = worker.drain()
    assert counts2["dead_letter"] == 1

    cx = dbmod.connect(db_path)
    try:
        dead = OutboxRepo.list_dead_letter(cx)
        pending = OutboxRepo.list_pending(cx)
    finally:
        cx.close()
    assert len(dead) == 1
    assert "permanent failure" in dead[0].last_error
    assert len(pending) == 0


def test_worker_processed_rows_dont_reappear_in_subsequent_drains(db_path):
    _seed_outbox(db_path, n=2)

    def dispatch(event_type: str, payload: dict) -> None:
        pass  # success

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=dispatch,
        max_attempts=3,
        backoff_base_seconds=0.0,
    )
    worker.drain()
    counts2 = worker.drain()  # second drain finds nothing
    assert counts2 == {"processed": 0, "failed": 0, "dead_letter": 0}


def test_worker_handles_mixed_outcomes(db_path):
    _seed_outbox(db_path, n=4)

    def dispatch(event_type: str, payload: dict) -> None:
        if payload["i"] % 2 == 0:
            raise DispatcherFailed("even fails")
        # odd succeeds

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=dispatch,
        max_attempts=5,
        backoff_base_seconds=0.0,
    )
    counts = worker.drain()
    assert counts["processed"] == 2  # the odd ones
    assert counts["failed"] == 2  # the even ones
    assert counts["dead_letter"] == 0


def test_worker_atomic_outbox_decimal_payload_round_trips(db_path):
    """A Decimal-bearing payload survives the atomic→outbox→worker round trip."""
    from decimal import Decimal

    cx = dbmod.connect(db_path)
    try:
        with atomic(cx) as txn:
            txn.add_outbox("amount.fired", {"amount_usd": Decimal("12345.67")})
    finally:
        cx.close()

    received: list[dict] = []

    def dispatch(event_type: str, payload: dict) -> None:
        received.append(payload)

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=dispatch,
        max_attempts=3,
        backoff_base_seconds=0.0,
    )
    worker.drain()

    assert received == [{"amount_usd": "12345.67"}]


# --- Dead-letter audit emission (M7 A.4 / SOC 2 CC4.2) ----------------------


def test_dead_letter_emits_audit_event(db_path):
    """When a row dead-letters, an OUTBOX_DEAD_LETTER audit row is written.

    SOC 2 CC4.2 / CC7.2 evidence: undelivered side-effects must surface
    through the same monitoring channel as gate decisions (the audit log).
    """
    import json

    from closegate_engine.workers.outbox import (
        DEAD_LETTER_ACTOR_ID,
        DEAD_LETTER_EVENT_TYPE,
        DispatcherFailed,
    )

    _seed_outbox(db_path, n=1)

    def always_fail(event_type: str, payload: dict) -> None:
        raise DispatcherFailed("downstream unreachable")

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=always_fail,
        max_attempts=2,
        backoff_base_seconds=0.0,
    )
    # First drain: attempt 1 fails (FAILED, not yet dead).
    counts1 = worker.drain()
    assert counts1["failed"] == 1
    assert counts1["dead_letter"] == 0

    # Second drain: attempt 2 hits max_attempts → DEAD_LETTER + audit.
    counts2 = worker.drain()
    assert counts2["dead_letter"] == 1

    cx = dbmod.connect(db_path)
    try:
        rows = cx.execute(
            "SELECT actor_id, rationale, payload_json FROM audit_events WHERE event_type = ?",
            (DEAD_LETTER_EVENT_TYPE,),
        ).fetchall()
    finally:
        cx.close()
    assert len(rows) == 1
    row = rows[0]
    assert row["actor_id"] == DEAD_LETTER_ACTOR_ID
    assert "test.event" in row["rationale"]
    assert "downstream unreachable" in row["rationale"]
    payload = json.loads(row["payload_json"])
    assert payload["event_type"] == "test.event"
    assert payload["attempts"] == 2
    assert "downstream unreachable" in payload["last_error"]


def test_no_audit_event_when_not_dead_letter(db_path):
    """Below max_attempts, failures don't emit OUTBOX_DEAD_LETTER."""
    from closegate_engine.workers.outbox import (
        DEAD_LETTER_EVENT_TYPE,
        DispatcherFailed,
    )

    _seed_outbox(db_path, n=1)

    def always_fail(event_type: str, payload: dict) -> None:
        raise DispatcherFailed("recoverable")

    worker = OutboxWorker(
        db_path=db_path,
        dispatcher=always_fail,
        max_attempts=5,
        backoff_base_seconds=0.0,
    )
    worker.drain()  # one failure, attempts=1 of 5

    cx = dbmod.connect(db_path)
    try:
        n = cx.execute(
            "SELECT COUNT(*) FROM audit_events WHERE event_type = ?",
            (DEAD_LETTER_EVENT_TYPE,),
        ).fetchone()[0]
    finally:
        cx.close()
    assert n == 0
