"""Approval-notifier Protocol — what every chat-side bot implements.

A notifier translates one closegate :class:`ApprovalEnvelope` into a
single chat-platform message that links back to the canonical web
record. It does NOT receive approval clicks; that path goes through
the web UI's distinct-actor SoD check.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ApprovalEnvelope:
    """The minimal payload a notifier needs.

    Constructed by the engine (``closegate_engine.engine.service``) when
    a gate decision routes to HITL. Reduced from the full audit context
    so notifiers can stay decoupled from internal models.
    """

    envelope_id: str               # ULID; same id surfaced in the inbox
    workflow: str                  # 'reconciliation' | 'ap_three_way' | ...
    summary: str                   # one-line human-readable
    deeplink_url: str              # canonical web URL where the action lives
    rule_text: str                 # verbatim policy clause
    rule_source: str               # 'policy.yaml#...' pointer
    tier: str                      # 'T2' | 'T3'
    requested_by: str              # actor_id (display label upstream)
    amount: Decimal | None = None
    currency: str | None = None
    requires_distinct_from: list[str] = field(default_factory=list)
    aged_business_days: int | None = None
    created_at_utc: datetime | None = None


@dataclass(frozen=True)
class EscalationEnvelope:
    """The payload for an ``escalation.notify`` event (M2.6 routing).

    Sibling of :class:`ApprovalEnvelope`. Carries enough context for a
    chat notifier to render a "manager review requested" card with a
    deeplink back to the canonical web record.
    """

    escalation_id: str             # ULID — matches escalations.id
    match_id: str                  # the proposed match being escalated
    workflow: str                  # 'reconciliation' | 'ap_three_way' | ...
    escalated_by: str              # actor_id of the requestor
    escalated_to: str | None       # named approver or None for "any manager"
    reason: str                    # verbatim free-form text
    deeplink_url: str              # canonical web URL — open this to act
    amount: Decimal | None = None
    currency: str | None = None
    created_at_utc: datetime | None = None


@dataclass(frozen=True)
class NotifierHealth:
    """Health surfaced on the dashboard alongside ingestion adapters."""

    name: str
    healthy: bool
    reason: str | None = None
    last_success_utc: datetime | None = None
    pending_count: int | None = None


@runtime_checkable
class ApprovalNotifier(Protocol):
    """Every chat-side approval bot satisfies this Protocol.

    Notifier instances are stateless beyond their config — no chat
    connection should outlive a single :meth:`notify` call.
    """

    name: str

    def notify(self, envelope: ApprovalEnvelope) -> None:
        """Post one message about the envelope to the chat channel.

        Implementations MUST be idempotent on ``envelope.envelope_id``:
        if the engine retries a notification, only one chat message
        should appear (use a thread reply with the envelope id, or
        suppress if already posted).

        Failures must NOT block the gate transaction — call this from
        the outbox worker, not inside ``txn.atomic()``.
        """
        ...

    def health(self) -> NotifierHealth:
        """Operational status for the dashboard."""
        ...


# Notifiers may *optionally* implement this duck-typed escalation hook.
# Not part of the Protocol on purpose — older notifiers that don't define
# it stay backward-compatible; the dispatcher uses ``getattr(..., None)``
# to detect the capability.
ESCALATION_NOTIFY_METHOD = "notify_escalation"


def notifier_supports_escalation(notifier: Any) -> bool:
    """True if ``notifier`` defines ``notify_escalation(envelope)``."""
    fn = getattr(notifier, ESCALATION_NOTIFY_METHOD, None)
    return callable(fn)
