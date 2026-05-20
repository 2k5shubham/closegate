"""Tests for the outbox → notifier dispatcher (M4 wiring)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from closegate_engine.notifiers import (
    APPROVAL_NOTIFY_EVENT,
    ApprovalEnvelope,
    ApprovalNotifier,
    NotifierDispatcher,
    NotifierHealth,
    envelope_to_payload,
    payload_to_envelope,
)
from closegate_engine.workers.outbox import DispatcherFailed


# ---------------------------------------------------------------------------
# Fixtures: a recording fake notifier and an exploding fake notifier
# ---------------------------------------------------------------------------


class _RecordingNotifier:
    name = "recording"

    def __init__(self):
        self.calls: list[ApprovalEnvelope] = []

    def notify(self, envelope: ApprovalEnvelope) -> None:
        self.calls.append(envelope)

    def health(self) -> NotifierHealth:
        return NotifierHealth(name=self.name, healthy=True)


class _ExplodingNotifier:
    name = "exploding"

    def notify(self, envelope: ApprovalEnvelope) -> None:
        raise RuntimeError(f"boom on {envelope.envelope_id}")

    def health(self) -> NotifierHealth:
        return NotifierHealth(name=self.name, healthy=False, reason="always explodes")


def _envelope(**overrides) -> ApprovalEnvelope:
    base = dict(
        envelope_id="01HX2K8AY7M3KJTBNT5RGD0FZA",
        workflow="reconciliation",
        summary="Confirm $26,106.97 fuzzy match",
        deeplink_url="/approvals/01HX2K8AY7M3KJTBNT5RGD0FZA",
        rule_text="Engine-source matches above $10,000 require human review.",
        rule_source="policy.yaml#override_policy",
        tier="T2",
        requested_by="engine:v1",
        amount=Decimal("26106.97"),
        currency="USD",
        requires_distinct_from=["engine:v1"],
        created_at_utc=datetime(2026, 5, 15, 14, 30, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return ApprovalEnvelope(**base)


# ---------------------------------------------------------------------------
# Payload round-trip
# ---------------------------------------------------------------------------


def test_envelope_round_trips_through_payload():
    env = _envelope()
    payload = envelope_to_payload(env)
    rebuilt = payload_to_envelope(payload)
    assert rebuilt == env


def test_payload_amount_is_string_for_json_safety():
    payload = envelope_to_payload(_envelope())
    assert payload["amount"] == "26106.97"
    assert isinstance(payload["amount"], str)


def test_payload_omits_optional_amount_currency():
    env = _envelope(amount=None, currency=None, created_at_utc=None)
    payload = envelope_to_payload(env)
    assert "amount" not in payload
    assert "currency" not in payload
    assert "created_at_utc" not in payload


# ---------------------------------------------------------------------------
# Dispatcher fan-out
# ---------------------------------------------------------------------------


def test_dispatcher_calls_every_registered_notifier():
    a = _RecordingNotifier()
    b = _RecordingNotifier()
    dispatcher = NotifierDispatcher(notifiers=[a, b])

    env = _envelope()
    dispatcher(APPROVAL_NOTIFY_EVENT, envelope_to_payload(env))

    assert len(a.calls) == 1 and a.calls[0].envelope_id == env.envelope_id
    assert len(b.calls) == 1 and b.calls[0].envelope_id == env.envelope_id


def test_dispatcher_skips_unrelated_event_types():
    rec = _RecordingNotifier()
    dispatcher = NotifierDispatcher(notifiers=[rec])

    # Outbox could carry ingestion-job events too — dispatcher must ignore.
    dispatcher("ingest.job.completed", {"job_id": "x"})

    assert rec.calls == []


def test_dispatcher_raises_dispatcher_failed_when_a_notifier_explodes():
    rec = _RecordingNotifier()
    bad = _ExplodingNotifier()
    dispatcher = NotifierDispatcher(notifiers=[rec, bad])

    with pytest.raises(DispatcherFailed, match="exploding"):
        dispatcher(APPROVAL_NOTIFY_EVENT, envelope_to_payload(_envelope()))

    # The healthy notifier must still have run before the failure surfaced.
    assert len(rec.calls) == 1


def test_dispatcher_failure_message_carries_envelope_id():
    bad = _ExplodingNotifier()
    dispatcher = NotifierDispatcher(notifiers=[bad])

    with pytest.raises(DispatcherFailed) as exc_info:
        dispatcher(APPROVAL_NOTIFY_EVENT, envelope_to_payload(_envelope()))

    assert "01HX2K8AY7M3KJTBNT5RGD0FZA" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Construction-time validation
# ---------------------------------------------------------------------------


def test_dispatcher_rejects_non_protocol_objects():
    class NotANotifier:
        pass

    with pytest.raises(TypeError, match="ApprovalNotifier Protocol"):
        NotifierDispatcher(notifiers=[NotANotifier()])


def test_empty_dispatcher_is_a_noop():
    dispatcher = NotifierDispatcher(notifiers=[])
    # No exception even when called with the right event type.
    dispatcher(APPROVAL_NOTIFY_EVENT, envelope_to_payload(_envelope()))
