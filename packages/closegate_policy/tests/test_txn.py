"""closegate_policy.txn — atomic transaction + idempotency primitives."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

import pytest

from closegate_policy.txn import (
    IdempotencyHit,
    atomic,
    lookup_idempotency,
    record_idempotency,
)


@pytest.fixture
def cx() -> sqlite3.Connection:
    """In-memory SQLite with the idempotency_keys + outbox tables."""
    cx = sqlite3.connect(":memory:")
    cx.row_factory = sqlite3.Row
    cx.execute(
        "CREATE TABLE idempotency_keys ("
        "  key TEXT PRIMARY KEY,"
        "  scope TEXT NOT NULL,"
        "  response_blob TEXT,"
        "  created_at_utc TEXT NOT NULL DEFAULT (datetime('now'))"
        ")"
    )
    cx.execute(
        "CREATE TABLE outbox ("
        "  id TEXT PRIMARY KEY,"
        "  event_type TEXT NOT NULL,"
        "  payload TEXT NOT NULL,"
        "  created_at_utc TEXT NOT NULL DEFAULT (datetime('now')),"
        "  attempts INTEGER NOT NULL DEFAULT 0,"
        "  status TEXT NOT NULL DEFAULT 'PENDING'"
        ")"
    )
    cx.execute(
        "CREATE TABLE matches (id TEXT PRIMARY KEY, state TEXT NOT NULL)"
    )
    return cx


# --- atomic() context manager ------------------------------------------------


def test_atomic_commits_state_on_success(cx):
    with atomic(cx) as txn:
        cx.execute("INSERT INTO matches(id, state) VALUES (?, ?)",
                   ("M1", "PROPOSED"))
    # State persisted
    row = cx.execute("SELECT state FROM matches WHERE id='M1'").fetchone()
    assert row["state"] == "PROPOSED"


def test_atomic_rolls_back_state_on_exception(cx):
    class Boom(Exception):
        pass

    with pytest.raises(Boom):
        with atomic(cx) as txn:
            cx.execute("INSERT INTO matches(id, state) VALUES (?, ?)",
                       ("M2", "PROPOSED"))
            raise Boom()
    row = cx.execute("SELECT * FROM matches WHERE id='M2'").fetchone()
    assert row is None


def test_atomic_commits_outbox_with_state(cx):
    with atomic(cx) as txn:
        cx.execute("INSERT INTO matches(id, state) VALUES (?, ?)",
                   ("M3", "CONFIRMED"))
        txn.add_outbox("slack.notify", {"match_id": "M3"})
        txn.add_outbox("metric.match_confirmed", {"amount_usd": "100.00"})
    # Both state + outbox entries persisted
    assert cx.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 2
    assert cx.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 1


def test_atomic_discards_outbox_on_exception(cx):
    class Boom(Exception):
        pass

    with pytest.raises(Boom):
        with atomic(cx) as txn:
            txn.add_outbox("slack.notify", {"x": 1})
            raise Boom()

    assert cx.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0


def test_atomic_outbox_entries_are_pending(cx):
    with atomic(cx) as txn:
        txn.add_outbox("evt", {"a": 1})

    row = cx.execute("SELECT status, attempts FROM outbox").fetchone()
    assert row["status"] == "PENDING"
    assert row["attempts"] == 0


def test_atomic_outbox_payload_is_json(cx):
    with atomic(cx) as txn:
        txn.add_outbox("evt", {"key": "value", "nested": [1, 2, 3]})

    row = cx.execute("SELECT payload FROM outbox").fetchone()
    assert json.loads(row["payload"]) == {"key": "value", "nested": [1, 2, 3]}


def test_atomic_outbox_handles_decimal_payload(cx):
    """Payload with Decimal values serializes via str() in the JSON encoder."""
    with atomic(cx) as txn:
        txn.add_outbox("evt", {"amount_usd": Decimal("12345.67")})

    row = cx.execute("SELECT payload FROM outbox").fetchone()
    assert json.loads(row["payload"]) == {"amount_usd": "12345.67"}


def test_atomic_outbox_ids_are_unique_within_transaction(cx):
    with atomic(cx) as txn:
        for i in range(5):
            txn.add_outbox(f"evt{i}", {"i": i})

    ids = [r["id"] for r in cx.execute("SELECT id FROM outbox").fetchall()]
    assert len(ids) == len(set(ids))


def test_atomic_no_outbox_no_problem(cx):
    """A transaction with no outbox entries commits cleanly."""
    with atomic(cx) as txn:
        cx.execute("INSERT INTO matches(id, state) VALUES (?, ?)",
                   ("M_NOOUT", "REJECTED"))
    assert cx.execute("SELECT COUNT(*) FROM matches").fetchone()[0] == 1
    assert cx.execute("SELECT COUNT(*) FROM outbox").fetchone()[0] == 0


# --- idempotency helpers ----------------------------------------------------


def test_lookup_idempotency_returns_none_for_unknown(cx):
    assert lookup_idempotency(cx, "never-recorded") is None


def test_record_then_lookup(cx):
    record_idempotency(
        cx,
        key="tool:propose:GL-1:SL-1",
        scope="(gl_entry_id, sl_entry_ids)",
        response_blob='{"match_id":"M1"}',
    )
    hit = lookup_idempotency(cx, "tool:propose:GL-1:SL-1")
    assert isinstance(hit, IdempotencyHit)
    assert hit.scope == "(gl_entry_id, sl_entry_ids)"
    assert hit.response_blob == '{"match_id":"M1"}'


def test_record_idempotency_is_insert_or_ignore(cx):
    """Re-recording the same key with a new response_blob is a no-op."""
    record_idempotency(cx, "k", "scope", '{"first": true}')
    record_idempotency(cx, "k", "scope", '{"second": true}')
    hit = lookup_idempotency(cx, "k")
    assert hit.response_blob == '{"first": true}'


def test_record_idempotency_inside_atomic_rolls_back(cx):
    """Recording inside an atomic block rolls back on exception."""
    class Boom(Exception):
        pass

    with pytest.raises(Boom):
        with atomic(cx) as txn:
            record_idempotency(cx, "k-roll", "scope", '{"x": 1}')
            raise Boom()

    assert lookup_idempotency(cx, "k-roll") is None
