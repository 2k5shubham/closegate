"""closegate_policy.audit — subscriber registry + emit + failure isolation."""

from __future__ import annotations

import logging

import pytest

from closegate_policy.audit import (
    AuditEvent,
    emit,
    reset_subscribers_for_tests,
    subscribe,
    unsubscribe,
)


@pytest.fixture(autouse=True)
def _reset_subs():
    reset_subscribers_for_tests()
    yield
    reset_subscribers_for_tests()


def _event(event_type: str = "MATCH_PROPOSED") -> AuditEvent:
    return AuditEvent(
        ts="2026-05-14T12:00:00+00:00",
        actor_id="human:alice",
        event_type=event_type,
        match_id="MATCH-1",
    )


# --- subscribe / emit -------------------------------------------------------


def test_subscribe_delivers_event():
    received: list[AuditEvent] = []
    subscribe(received.append)
    emit(_event())
    assert len(received) == 1
    assert received[0].event_type == "MATCH_PROPOSED"


def test_subscribe_idempotent():
    received: list[AuditEvent] = []
    subscribe(received.append)
    subscribe(received.append)   # same callable twice
    emit(_event())
    assert len(received) == 1


def test_multiple_subscribers_all_fire():
    a: list[AuditEvent] = []
    b: list[AuditEvent] = []
    subscribe(a.append)
    subscribe(b.append)
    emit(_event())
    assert len(a) == 1
    assert len(b) == 1


def test_unsubscribe():
    received: list[AuditEvent] = []
    subscribe(received.append)
    assert unsubscribe(received.append) is True
    emit(_event())
    assert received == []


def test_unsubscribe_unknown_returns_false():
    assert unsubscribe(lambda e: None) is False


def test_subscribe_can_be_used_as_decorator():
    received: list[AuditEvent] = []

    @subscribe
    def handler(event: AuditEvent) -> None:
        received.append(event)

    emit(_event())
    assert len(received) == 1


# --- failure isolation -------------------------------------------------------


def test_subscriber_failure_does_not_propagate(caplog):
    received: list[AuditEvent] = []

    def boom(event: AuditEvent) -> None:
        raise RuntimeError("subscriber broke")

    subscribe(boom)
    subscribe(received.append)

    with caplog.at_level(logging.ERROR, logger="closegate_policy.audit"):
        emit(_event())            # must NOT raise

    # The well-behaved subscriber still received the event.
    assert len(received) == 1
    # The failure is in the log.
    assert any("subscriber broke" in r.message or "raised" in r.message
               for r in caplog.records)


def test_subscriber_failure_does_not_stop_later_subscribers():
    received: list[AuditEvent] = []

    def boom_first(event: AuditEvent) -> None:
        raise ValueError("nope")

    subscribe(boom_first)
    subscribe(received.append)

    emit(_event())  # boom_first fails silently; received still gets called
    assert len(received) == 1


# --- AuditEvent shape -------------------------------------------------------


def test_audit_event_minimal_construction():
    e = AuditEvent(
        ts="2026-05-14T12:00:00+00:00",
        actor_id="engine:v1",
        event_type="MATCH_PROPOSED",
    )
    assert e.match_id is None
    assert e.payload == {}


def test_audit_event_is_immutable():
    e = _event()
    with pytest.raises(Exception):  # frozen dataclass -> FrozenInstanceError
        e.event_type = "X"  # type: ignore[misc]
