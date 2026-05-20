"""Microsoft Teams approval notifier (M4.2).

POSTs an Adaptive Card 1.5 per approval envelope (and per escalation
envelope) to a Teams Incoming Webhook URL. The card carries a
deeplink "Open in closegate" button — Teams *notifies*, closegate
*gates*. Same SoD discipline as the Slack notifier.

Default behavior:

- ``notify(envelope)`` POSTs :meth:`_render_adaptive_card` to the
  configured webhook URL.
- ``notify_escalation(envelope)`` POSTs
  :meth:`_render_escalation_card`.

Both methods raise :class:`TeamsPostFailed` on any non-OK response
so the outbox dispatcher retries with backoff.

Setup (5 min — Incoming Webhook path):

1. In the target Teams channel: *Connectors* → *Incoming Webhook* →
   name "closegate" → upload icon → copy URL. Tenant-locked on a
   per-channel basis; no admin approval required in most orgs.
2. Store the URL as ``TEAMS_WEBHOOK_URL`` in your secrets manager.
3. Wire the notifier:

   .. code-block:: python

      from closegate_engine.notifiers import TeamsNotifier, NotifierDispatcher
      teams = TeamsNotifier(web_base_url="https://app.example.com")
      dispatcher = NotifierDispatcher(notifiers=[teams])

For the **Microsoft Graph** delivery path (per-user mentions, richer
audit trail), subclass :class:`TeamsNotifier` and override ``_post``
to use Graph's ``/teams/{team-id}/channels/{channel-id}/messages``
endpoint instead.

Override :meth:`_render_adaptive_card` or
:meth:`_render_escalation_card` to customize the card without
re-implementing the POST.

Idempotency: Adaptive Cards lack first-class metadata; the dispatcher
keys on envelope id when retrying via the outbox.
"""

from __future__ import annotations

from typing import Any

from closegate_policy.clock import gate_now_utc

from closegate_engine.notifiers.base import (
    ApprovalEnvelope,
    EscalationEnvelope,
    NotifierHealth,
)


class TeamsPostFailed(RuntimeError):
    """Raised when the Teams webhook POST returns a non-2xx response."""


class TeamsNotifier:
    """Working Teams notifier — POST to an Incoming Webhook URL out of the box.

    Constructed with your web origin. Reads the webhook URL from the
    configured env var (default ``TEAMS_WEBHOOK_URL``) at call time so
    URL rotation doesn't require a restart.
    """

    name = "teams"

    def __init__(
        self,
        *,
        web_base_url: str,
        webhook_url_env: str = "TEAMS_WEBHOOK_URL",
        timeout_seconds: float = 10.0,
    ):
        self.web_base_url = web_base_url.rstrip("/")
        self.webhook_url_env = webhook_url_env
        self.timeout_seconds = timeout_seconds

    def notify(self, envelope: ApprovalEnvelope) -> None:
        """Post one approval envelope to the configured Teams channel."""
        self._post(self._render_adaptive_card(envelope))

    def _post(self, card_payload: dict[str, Any]) -> None:
        """Single source of HTTP truth for both notify methods."""
        import os

        import httpx

        url = os.environ.get(self.webhook_url_env)
        if not url:
            raise TeamsPostFailed(
                f"{self.webhook_url_env} not set; cannot post to Teams"
            )

        try:
            response = httpx.post(
                url,
                json=card_payload,
                headers={"Content-Type": "application/json; charset=utf-8"},
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise TeamsPostFailed(f"Teams POST transport failed: {exc}") from exc

        if response.status_code >= 400:
            raise TeamsPostFailed(
                f"Teams webhook returned HTTP {response.status_code}: {response.text}"
            )

    def health(self) -> NotifierHealth:
        import os

        if not os.environ.get(self.webhook_url_env):
            return NotifierHealth(
                name=self.name,
                healthy=False,
                reason=f"{self.webhook_url_env} not set in environment",
            )
        return NotifierHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    # --- Adaptive Card template (Adaptive Cards 1.5; Teams-compatible) -----

    def _render_adaptive_card(self, envelope: ApprovalEnvelope) -> dict[str, Any]:
        """Return a Teams-compatible Adaptive Card payload.

        Wraps the Adaptive Card in the ``message`` envelope Teams expects
        for incoming-webhook POSTs.
        """
        amount_str = (
            f"{envelope.currency or ''} {envelope.amount}"
            if envelope.amount is not None
            else "—"
        ).strip()
        url = f"{self.web_base_url}/approvals/{envelope.envelope_id}"
        tier_color = {"T2": "Warning", "T3": "Attention"}.get(envelope.tier, "Default")

        body: list[dict[str, Any]] = [
            {
                "type": "TextBlock",
                "text": f"closegate approval needed ({envelope.tier})",
                "weight": "Bolder",
                "size": "Medium",
                "color": tier_color,
            },
            {
                "type": "TextBlock",
                "text": envelope.summary,
                "wrap": True,
                "weight": "Bolder",
            },
            {
                "type": "TextBlock",
                "text": envelope.rule_text,
                "wrap": True,
                "isSubtle": True,
            },
            {
                "type": "TextBlock",
                "text": envelope.rule_source,
                "wrap": True,
                "isSubtle": True,
                "size": "Small",
            },
            {
                "type": "FactSet",
                "facts": [
                    {"title": "Workflow", "value": envelope.workflow},
                    {"title": "Amount", "value": amount_str},
                    {"title": "Requested by", "value": envelope.requested_by},
                    {
                        "title": "Distinct actor required",
                        "value": (
                            "any ≠ " + ", ".join(envelope.requires_distinct_from)
                            if envelope.requires_distinct_from
                            else "n/a"
                        ),
                    },
                ],
            },
            {
                "type": "TextBlock",
                "text": f"Envelope {envelope.envelope_id} · approval state lives in closegate, not Teams.",
                "size": "Small",
                "isSubtle": True,
                "wrap": True,
            },
        ]
        if envelope.aged_business_days is not None and envelope.aged_business_days > 0:
            body.insert(2, {
                "type": "TextBlock",
                "text": f"⏳ Aged {envelope.aged_business_days} business days — escalation imminent.",
                "color": "Attention",
                "wrap": True,
            })

        return {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.5",
                        "body": body,
                        "actions": [
                            {
                                "type": "Action.OpenUrl",
                                "title": "Open in closegate",
                                "url": url,
                                "style": "positive",
                            },
                        ],
                    },
                },
            ],
        }

    # --- Escalation hook (M2.6 routing) -----------------------------------

    def notify_escalation(self, envelope: EscalationEnvelope) -> None:
        """Post an escalation Adaptive Card to the configured Teams channel."""
        self._post(self._render_escalation_card(envelope))

    def _render_escalation_card(self, envelope: EscalationEnvelope) -> dict[str, Any]:
        """Adaptive Card 1.5 payload for an escalation envelope."""
        amount_str = (
            f"{envelope.currency or ''} {envelope.amount}"
            if envelope.amount is not None
            else "—"
        ).strip()
        url = f"{self.web_base_url}/matches/{envelope.match_id}?escalation={envelope.escalation_id}"
        target = envelope.escalated_to or "any approver"

        body: list[dict[str, Any]] = [
            {
                "type": "TextBlock",
                "text": "closegate manager review requested",
                "weight": "Bolder",
                "size": "Medium",
                "color": "Warning",
            },
            {
                "type": "TextBlock",
                "text": (
                    f"{envelope.escalated_by} escalated match "
                    f"{envelope.match_id} to {target}."
                ),
                "wrap": True,
                "weight": "Bolder",
            },
            {
                "type": "TextBlock",
                "text": envelope.reason,
                "wrap": True,
                "isSubtle": True,
            },
            {
                "type": "FactSet",
                "facts": [
                    {"title": "Workflow", "value": envelope.workflow},
                    {"title": "Amount", "value": amount_str},
                    {"title": "Escalated by", "value": envelope.escalated_by},
                    {"title": "Awaiting", "value": target},
                ],
            },
            {
                "type": "TextBlock",
                "text": (
                    f"Escalation {envelope.escalation_id} · resolution lives "
                    f"in closegate, not Teams."
                ),
                "size": "Small",
                "isSubtle": True,
                "wrap": True,
            },
        ]

        return {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.5",
                        "body": body,
                        "actions": [
                            {
                                "type": "Action.OpenUrl",
                                "title": "Open in closegate",
                                "url": url,
                                "style": "positive",
                            },
                        ],
                    },
                },
            ],
        }
