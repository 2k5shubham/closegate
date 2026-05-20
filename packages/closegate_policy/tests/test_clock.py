"""clock module — single source of UTC time, fake_now() for tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from closegate_policy.clock import fake_now, gate_now_utc


def test_gate_now_utc_returns_aware_datetime():
    now = gate_now_utc()
    assert now.tzinfo is not None
    assert now.utcoffset().total_seconds() == 0


def test_fake_now_overrides():
    fixed = datetime(2026, 5, 14, 12, 30, tzinfo=UTC)
    with fake_now(fixed):
        assert gate_now_utc() == fixed


def test_fake_now_restores_after_context():
    real_before = gate_now_utc()
    fixed = datetime(2026, 5, 14, 12, 30, tzinfo=UTC)
    with fake_now(fixed):
        assert gate_now_utc() == fixed
    real_after = gate_now_utc()
    # Both should be real (within a few seconds).
    assert (real_after - real_before).total_seconds() < 5
    assert real_after != fixed


def test_fake_now_rejects_naive_datetime():
    naive = datetime(2026, 5, 14, 12, 30)
    with pytest.raises(ValueError, match="naive"):
        with fake_now(naive):
            pass


def test_fake_now_nesting():
    a = datetime(2026, 1, 1, tzinfo=UTC)
    b = datetime(2026, 6, 1, tzinfo=UTC)
    with fake_now(a):
        assert gate_now_utc() == a
        with fake_now(b):
            assert gate_now_utc() == b
        # Inner context restored.
        assert gate_now_utc() == a
