"""Outbox → notifier glue.

Bridges the engine's transactional outbox (which only knows
``(event_type, payload)``) to the typed :class:`ApprovalNotifier`
Protocol. One dispatcher fans out to N registered notifiers (Slack,
Teams, custom) so adopters can wire any combination without changing
the gate or the outbox worker.

Wiring:

    from closegate_engine.notifiers import SlackNotifier, TeamsNotifier
    from closegate_engine.notifiers.dispatcher import NotifierDispatcher
    from closegate_engine.workers.outbox import OutboxWorker

    dispatcher = NotifierDispatcher(notifiers=[
        MySlack(channel_id="C123", web_base_url="https://app.example.com"),
        MyTeams(web_base_url="https://app.example.com"),
    ])
    worker = OutboxWorker(db_path="data/recon.db", dispatcher=dispatcher)
    worker.run_forever(poll_interval_seconds=10)

Event shape produced by the gate:

    event_type: "approval.notify"
    payload: {<the ApprovalEnvelope as a JSON-safe dict>}

A notifier's exception is logged and counted toward the outbox row's
``max_attempts`` retry budget; one failing notifier does NOT block
the others.
"""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from closegate_engine.notifiers.base import (
    ApprovalEnvelope,
    ApprovalNotifier,
    EscalationEnvelope,
    notifier_supports_escalation,
)
from closegate_engine.workers.outbox import DispatcherFailed

logger = logging.getLogger("closegate_engine.notifiers.dispatcher")


# Event types the gate writes to the outbox
APPROVAL_NOTIFY_EVENT = "approval.notify"
ESCALATION_NOTIFY_EVENT = "escalation.notify"


def envelope_to_payload(envelope: ApprovalEnvelope) -> dict[str, Any]:
    """Serialize an ApprovalEnvelope to a JSON-safe dict (Decimal → str)."""
    payload: dict[str, Any] = {
        "envelope_id": envelope.envelope_id,
        "workflow": envelope.workflow,
        "summary": envelope.summary,
        "deeplink_url": envelope.deeplink_url,
        "rule_text": envelope.rule_text,
        "rule_source": envelope.rule_source,
        "tier": envelope.tier,
        "requested_by": envelope.requested_by,
        "requires_distinct_from": list(envelope.requires_distinct_from),
        "aged_business_days": envelope.aged_business_days,
    }
    if envelope.amount is not None:
        payload["amount"] = str(envelope.amount)
    if envelope.currency is not None:
        payload["currency"] = envelope.currency
    if envelope.created_at_utc is not None:
        payload["created_at_utc"] = envelope.created_at_utc.isoformat()
    return payload


def escalation_to_payload(envelope: EscalationEnvelope) -> dict[str, Any]:
    """Serialize an EscalationEnvelope to a JSON-safe dict."""
    payload: dict[str, Any] = {
        "escalation_id": envelope.escalation_id,
        "match_id": envelope.match_id,
        "workflow": envelope.workflow,
        "escalated_by": envelope.escalated_by,
        "escalated_to": envelope.escalated_to,
        "reason": envelope.reason,
        "deeplink_url": envelope.deeplink_url,
    }
    if envelope.amount is not None:
        payload["amount"] = str(envelope.amount)
    if envelope.currency is not None:
        payload["currency"] = envelope.currency
    if envelope.created_at_utc is not None:
        payload["created_at_utc"] = envelope.created_at_utc.isoformat()
    return payload


def payload_to_escalation(payload: dict[str, Any]) -> EscalationEnvelope:
    """Reconstruct an EscalationEnvelope from a JSON-safe payload."""
    amount = payload.get("amount")
    created_at = payload.get("created_at_utc")
    return EscalationEnvelope(
        escalation_id=payload["escalation_id"],
        match_id=payload["match_id"],
        workflow=payload.get("workflow", "reconciliation"),
        escalated_by=payload["escalated_by"],
        escalated_to=payload.get("escalated_to"),
        reason=payload["reason"],
        deeplink_url=payload.get(
            "deeplink_url", f"/matches/{payload['match_id']}"
        ),
        amount=Decimal(amount) if amount is not None else None,
        currency=payload.get("currency"),
        created_at_utc=(
            datetime.fromisoformat(created_at) if created_at else None
        ),
    )


def payload_to_envelope(payload: dict[str, Any]) -> ApprovalEnvelope:
    """Reconstruct an ApprovalEnvelope from a JSON-safe payload (str → Decimal)."""
    amount = payload.get("amount")
    created_at = payload.get("created_at_utc")
    return ApprovalEnvelope(
        envelope_id=payload["envelope_id"],
        workflow=payload["workflow"],
        summary=payload["summary"],
        deeplink_url=payload["deeplink_url"],
        rule_text=payload["rule_text"],
        rule_source=payload["rule_source"],
        tier=payload["tier"],
        requested_by=payload["requested_by"],
        amount=Decimal(amount) if amount is not None else None,
        currency=payload.get("currency"),
        requires_distinct_from=list(payload.get("requires_distinct_from", [])),
        aged_business_days=payload.get("aged_business_days"),
        created_at_utc=(
            datetime.fromisoformat(created_at) if created_at else None
        ),
    )


class NotifierDispatcher:
    """Outbox-compatible callable that fans out to registered notifiers.

    Implements the ``Dispatcher`` shape expected by
    :class:`closegate_engine.workers.outbox.OutboxWorker` —
    ``__call__(event_type, payload)``.

    Behavior:

    - For ``approval.notify`` events, calls every registered notifier
      with the reconstructed envelope.
    - For other event types, no-ops (so the same outbox can carry
      non-notifier events without this dispatcher complaining).
    - If any notifier raises, logs + raises :class:`DispatcherFailed`
      so the outbox retries the row. Surviving notifiers still ran.
    """

    def __init__(self, notifiers: list[ApprovalNotifier]):
        for n in notifiers:
            if not isinstance(n, ApprovalNotifier):
                raise TypeError(
                    f"{n!r} does not satisfy the ApprovalNotifier Protocol"
                )
        self.notifiers = list(notifiers)

    def __call__(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == APPROVAL_NOTIFY_EVENT:
            self._dispatch_approval(payload)
        elif event_type == ESCALATION_NOTIFY_EVENT:
            self._dispatch_escalation(payload)
        # Other event types: silently skip — the outbox can carry events
        # we don't own (e.g. ingestion.job.completed).

    def _dispatch_approval(self, payload: dict[str, Any]) -> None:
        envelope = payload_to_envelope(payload)
        failures: list[tuple[str, Exception]] = []
        for notifier in self.notifiers:
            try:
                notifier.notify(envelope)
            except Exception as exc:
                logger.warning(
                    "notifier %s failed for envelope %s: %s",
                    notifier.name, envelope.envelope_id, exc,
                )
                failures.append((notifier.name, exc))

        if failures:
            names = ", ".join(name for name, _ in failures)
            raise DispatcherFailed(
                f"notifier(s) failed for envelope {envelope.envelope_id}: {names}"
            )

    def _dispatch_escalation(self, payload: dict[str, Any]) -> None:
        """Fan out an escalation envelope to notifiers that opt in.

        Notifiers without ``notify_escalation`` are silently skipped —
        the dispatcher does not force every notifier to implement
        escalation rendering (backward compat with M4 v0.1 scaffolds).
        """
        envelope = payload_to_escalation(payload)
        failures: list[tuple[str, Exception]] = []
        for notifier in self.notifiers:
            if not notifier_supports_escalation(notifier):
                continue
            try:
                notifier.notify_escalation(envelope)
            except Exception as exc:
                logger.warning(
                    "notifier %s failed for escalation %s: %s",
                    notifier.name, envelope.escalation_id, exc,
                )
                failures.append((notifier.name, exc))

        if failures:
            names = ", ".join(name for name, _ in failures)
            raise DispatcherFailed(
                f"notifier(s) failed for escalation {envelope.escalation_id}: {names}"
            )
