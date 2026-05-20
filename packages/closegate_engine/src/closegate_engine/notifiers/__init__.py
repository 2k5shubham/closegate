"""Approval-channel notifiers: surface T2/T3 envelopes to humans.

When the gate routes a decision to HITL, an approval envelope lands in
the in-app inbox. For teams that live in Slack or Teams, the same
envelope can fire a chat-side notification with a deeplink back to the
canonical web record.

Critical design rule: **the chat message is a notification, not the
state**. The approval state always lives in closegate's audit-logged
inbox. Slack/Teams buttons deeplink back to the web record where the
distinct-actor SoD check fires; we never accept "Bob clicked Approve
in Slack" as the system of record. This is what stops a compromised
chat token from forging approvals.

Public surface:

- :class:`ApprovalNotifier` — Protocol every notifier implements
- :class:`SlackNotifier` — Slack Block Kit scaffold (M4.1 alpha)
- :class:`TeamsNotifier` — Microsoft Teams Adaptive Cards scaffold (M4.2 alpha)

Both notifiers are scaffolds — adopters wire credentials + post URL.
The message templates are production-ready; the transport is the
extension point.
"""

from closegate_engine.notifiers.base import (
    ApprovalEnvelope,
    ApprovalNotifier,
    EscalationEnvelope,
    NotifierHealth,
    notifier_supports_escalation,
)
from closegate_engine.notifiers.dispatcher import (
    APPROVAL_NOTIFY_EVENT,
    ESCALATION_NOTIFY_EVENT,
    NotifierDispatcher,
    envelope_to_payload,
    escalation_to_payload,
    payload_to_envelope,
    payload_to_escalation,
)
from closegate_engine.notifiers.slack import SlackNotifier
from closegate_engine.notifiers.teams import TeamsNotifier

__all__ = [
    "APPROVAL_NOTIFY_EVENT",
    "ESCALATION_NOTIFY_EVENT",
    "ApprovalEnvelope",
    "ApprovalNotifier",
    "EscalationEnvelope",
    "NotifierDispatcher",
    "NotifierHealth",
    "SlackNotifier",
    "TeamsNotifier",
    "envelope_to_payload",
    "envelope_to_payload",
    "escalation_to_payload",
    "notifier_supports_escalation",
    "payload_to_envelope",
    "payload_to_escalation",
]
