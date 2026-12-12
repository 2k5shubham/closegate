"""closegate_engine.workers.aged_exception — sweeper integration tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from closegate_engine.domain.models import (
    ActorKind,
    EntrySide,
    EntryState,
)
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import ActorRepo
from closegate_engine.workers.aged_exception import (
    ESCALATED_EVENT_TYPE,
    SWEEPER_ACTOR_ID,
    AgedExceptionSweeper,
)
from closegate_policy.calendar import Calendar
from closegate_policy.clock import fake_now


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)
    finally:
        cx.close()
    return db


def _seed_exception_entry(
    db_path: Path,
    *,
    entry_id: str,
    days_ago: int,
    side: EntrySide = EntrySide.GL,
    account_code: str = "1110",
    amount: str = "1000.00",
) -> None:
    """Seed one EXCEPTION-state entry with a timestamp `days_ago` days back."""
    cx = dbmod.connect(db_path)
    try:
        ts = (datetime.now(UTC) - timedelta(days=days_ago)).isoformat()
        cx.execute(
            "INSERT INTO entries(entry_id, side, account_code, account_name, "
            "amount, currency, counterparty, reference, ts, state) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                entry_id,
                side.value,
                account_code,
                "Test Account",
                amount,
                "USD",
                "Test Vendor",
                "REF-TEST",
                ts,
                EntryState.EXCEPTION.value,
            ),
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


# --- Basic sweep behaviour --------------------------------------------------


def test_sweeper_escalates_aged_exception(db_path):
    _seed_exception_entry(db_path, entry_id="E-AGED", days_ago=14)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    counts = sweeper.run()

    assert counts.scanned == 1
    assert counts.escalated == 1
    assert counts.skipped_already_escalated == 0

    rows = _audit_rows(db_path, event_type=ESCALATED_EVENT_TYPE)
    assert len(rows) == 1
    assert rows[0]["entry_id"] == "E-AGED"
    assert rows[0]["actor_id"] == SWEEPER_ACTOR_ID
    payload = json.loads(rows[0]["payload_json"])
    assert payload["entry_id"] == "E-AGED"
    assert payload["age_business_days"] >= 5


def test_sweeper_skips_recent_exception(db_path):
    _seed_exception_entry(db_path, entry_id="E-FRESH", days_ago=1)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    counts = sweeper.run()

    assert counts.scanned == 1
    assert counts.escalated == 0
    rows = _audit_rows(db_path, event_type=ESCALATED_EVENT_TYPE)
    assert rows == []


def test_sweeper_idempotent(db_path):
    """Running the sweeper twice produces only one audit row per entry."""
    _seed_exception_entry(db_path, entry_id="E-IDEM", days_ago=14)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    counts1 = sweeper.run()
    counts2 = sweeper.run()

    assert counts1.escalated == 1
    assert counts2.escalated == 0
    assert counts2.skipped_already_escalated == 1
    rows = _audit_rows(db_path, event_type=ESCALATED_EVENT_TYPE)
    assert len(rows) == 1


def test_sweeper_skips_sl_side_entries(db_path):
    """Sweeper only acts on GL-side exceptions; SL exceptions mirror their GL."""
    _seed_exception_entry(db_path, entry_id="GL-AGED", days_ago=14, side=EntrySide.GL)
    _seed_exception_entry(db_path, entry_id="SL-AGED", days_ago=14, side=EntrySide.SL)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    counts = sweeper.run()

    assert counts.scanned == 1  # only the GL row scanned
    assert counts.escalated == 1
    rows = _audit_rows(db_path, event_type=ESCALATED_EVENT_TYPE)
    assert len(rows) == 1
    assert rows[0]["entry_id"] == "GL-AGED"


def test_sweeper_handles_no_exceptions(db_path):
    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    counts = sweeper.run()

    assert counts.scanned == 0
    assert counts.escalated == 0


def test_sweeper_provisions_sweeper_actor(db_path):
    """The sweeper's audit writes need its actor to exist (FK constraint)."""
    _seed_exception_entry(db_path, entry_id="E1", days_ago=14)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )
    sweeper.run()

    cx = dbmod.connect(db_path)
    try:
        actor = ActorRepo.get(cx, SWEEPER_ACTOR_ID)
    finally:
        cx.close()
    assert actor is not None
    assert actor.kind == ActorKind.ENGINE


# --- Outbox integration -----------------------------------------------------


def test_sweeper_with_outbox_event_type_queues_event(db_path):
    _seed_exception_entry(db_path, entry_id="E-OBX", days_ago=14)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
        outbox_event_type="exception.escalated.slack",
    )
    sweeper.run()

    cx = dbmod.connect(db_path)
    try:
        rows = cx.execute("SELECT event_type, payload FROM outbox").fetchall()
    finally:
        cx.close()

    assert len(rows) == 1
    assert rows[0]["event_type"] == "exception.escalated.slack"
    payload = json.loads(rows[0]["payload"])
    assert payload["entry_id"] == "E-OBX"
    assert payload["age_business_days"] >= 5


def test_sweeper_without_outbox_event_type_skips_outbox(db_path):
    _seed_exception_entry(db_path, entry_id="E-NO-OBX", days_ago=14)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
        outbox_event_type=None,
    )
    sweeper.run()

    cx = dbmod.connect(db_path)
    try:
        n = cx.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
    finally:
        cx.close()
    assert n == 0


# --- Determinism via fake_now -----------------------------------------------


def test_sweeper_uses_clock_module(db_path):
    """Sweeper reads time via gate_now_utc(); fake_now() shifts it deterministically."""
    # Seed an entry timestamped at a known point
    _seed_exception_entry(db_path, entry_id="E-CLOCK", days_ago=0)

    # Pretend it's 30 days later — the entry should be aged
    fake_future = datetime.now(UTC) + timedelta(days=30)

    sweeper = AgedExceptionSweeper(
        db_path=db_path,
        threshold_business_days=5,
        calendar=Calendar.US_FEDERAL,
    )

    with fake_now(fake_future):
        counts = sweeper.run()

    assert counts.escalated == 1
