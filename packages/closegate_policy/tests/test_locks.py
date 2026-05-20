"""closegate_policy.locks — advisory single-writer locks against SQLite."""

from __future__ import annotations

import sqlite3

import pytest

from closegate_policy.locks import (
    LockHeld,
    acquire,
    advisory,
    lookup_holder,
    release,
)


@pytest.fixture
def cx() -> sqlite3.Connection:
    """In-memory SQLite with the advisory_locks table.

    Mirrors the schema in the engine's schema.sql so we can test the
    locks layer without a full engine bootstrap.
    """
    cx = sqlite3.connect(":memory:")
    cx.execute(
        "CREATE TABLE advisory_locks ("
        "  key TEXT PRIMARY KEY,"
        "  acquired_at_utc TEXT NOT NULL,"
        "  holder_id TEXT"
        ")"
    )
    return cx


# --- low-level acquire/release ---------------------------------------------


def test_acquire_succeeds_first_time(cx):
    assert acquire(cx, "k1", holder_id="alice") is True


def test_acquire_fails_when_held(cx):
    assert acquire(cx, "k1", holder_id="alice") is True
    assert acquire(cx, "k1", holder_id="bob") is False


def test_release_returns_true_when_held(cx):
    acquire(cx, "k1", holder_id="alice")
    assert release(cx, "k1") is True


def test_release_returns_false_when_not_held(cx):
    assert release(cx, "never-acquired") is False


def test_release_then_reacquire(cx):
    assert acquire(cx, "k1", holder_id="alice") is True
    assert release(cx, "k1") is True
    assert acquire(cx, "k1", holder_id="bob") is True


def test_lookup_holder(cx):
    assert lookup_holder(cx, "k1") is None
    acquire(cx, "k1", holder_id="alice")
    assert lookup_holder(cx, "k1") == "alice"
    release(cx, "k1")
    assert lookup_holder(cx, "k1") is None


def test_lookup_holder_returns_none_for_no_holder_id(cx):
    """A lock acquired without holder_id returns None on lookup."""
    acquire(cx, "k1", holder_id=None)
    assert lookup_holder(cx, "k1") is None


# --- advisory context manager ----------------------------------------------


def test_advisory_acquires_and_releases(cx):
    with advisory(cx, "k1", holder_id="alice"):
        assert lookup_holder(cx, "k1") == "alice"
    # Lock is released after the context exits
    assert lookup_holder(cx, "k1") is None


def test_advisory_releases_on_exception(cx):
    class Boom(Exception):
        pass

    with pytest.raises(Boom):
        with advisory(cx, "k1", holder_id="alice"):
            raise Boom()

    # Lock released even on exception
    assert lookup_holder(cx, "k1") is None


def test_advisory_raises_lockheld_when_already_held(cx):
    acquire(cx, "k1", holder_id="alice")
    with pytest.raises(LockHeld) as exc_info:
        with advisory(cx, "k1", holder_id="bob"):
            pass
    assert exc_info.value.key == "k1"
    assert exc_info.value.holder_id == "alice"


def test_advisory_lockheld_message_includes_holder(cx):
    acquire(cx, "k1", holder_id="alice")
    with pytest.raises(LockHeld, match="held by 'alice'"):
        with advisory(cx, "k1", holder_id="bob"):
            pass


def test_advisory_concurrent_keys_are_independent(cx):
    """Two different keys can be held simultaneously."""
    with advisory(cx, "k1", holder_id="alice"):
        with advisory(cx, "k2", holder_id="bob"):
            assert lookup_holder(cx, "k1") == "alice"
            assert lookup_holder(cx, "k2") == "bob"
    # Both released
    assert lookup_holder(cx, "k1") is None
    assert lookup_holder(cx, "k2") is None
