"""Slack approval notifier (M4.1).

Posts a Slack Block Kit message per approval envelope (and per
escalation envelope) with an "Open in closegate" deeplink button.
The button does **not** submit the approval — it opens the canonical
web record where the distinct-actor SoD check fires.

> **Why no in-Slack approve button?** Slack delivers signed
> interactive payloads, but accepting them as approvals would make
> Slack a co-signer of every audit record. That's bad for SoD (a
> compromised Slack token can forge envelopes) and worse for
> retention (Slack workspaces don't meet 7-year financial-records
> retention out of the box). The deeplink keeps the gate
> authoritative and lets Slack do what it's good at: *notify*.

Default behavior:

- ``notify(envelope)`` POSTs to ``chat.postMessage`` with
  :meth:`_render_blocks` as the Block Kit body, the envelope
  summary as fallback text, and the envelope id in message
  metadata for engine-side dedup.
- ``notify_escalation(envelope)`` does the same with
  :meth:`_render_escalation_blocks`.

Both methods raise on HTTP / Slack-API errors so the
``NotifierDispatcher`` retries via the outbox.

Setup (5 min):

1. Create a Slack app at <https://api.slack.com/apps>; add scope
   ``chat:write`` (and ``chat:write.public`` if the bot may need
   to post to channels it isn't a member of).
2. Install to your workspace; copy the bot user OAuth token
   (``xoxb-...``).
3. Store as ``SLACK_BOT_TOKEN`` in your secrets manager.
4. Wire the notifier:

   .. code-block:: python

      from closegate_engine.notifiers import SlackNotifier, NotifierDispatcher
      slack = SlackNotifier(
          channel_id="C09EXAMPLE",                 # Slack channel id
          web_base_url="https://app.example.com",  # closegate web origin
      )
      dispatcher = NotifierDispatcher(notifiers=[slack])
      # plug into closegate_engine.workers.outbox.OutboxWorker

Override :meth:`_render_blocks` (approval) or
:meth:`_render_escalation_blocks` (escalation) to customize the card
appearance without re-implementing the POST.
"""

from __future__ import annotations

from typing import Any

from closegate_policy.clock import gate_now_utc

from closegate_engine.notifiers.base import (
    ApprovalEnvelope,
    EscalationEnvelope,
    NotifierHealth,
)

_SLACK_POST_URL = "https://slack.com/api/chat.postMessage"


class SlackPostFailed(RuntimeError):
    """Raised when Slack's chat.postMessage returns a non-OK response."""


class SlackNotifier:
    """Working Slack notifier — POST to chat.postMessage out of the box.

    Constructed with the target channel id + your web origin. Reads the
    bot token from the configured env var (default ``SLACK_BOT_TOKEN``)
    at call time so token rotation doesn't require a restart.
    """

    name = "slack"

    def __init__(
        self,
        *,
        channel_id: str,
        web_base_url: str,
        bot_token_env: str = "SLACK_BOT_TOKEN",
        timeout_seconds: float = 10.0,
    ):
        self.channel_id = channel_id
        self.web_base_url = web_base_url.rstrip("/")
        self.bot_token_env = bot_token_env
        self.timeout_seconds = timeout_seconds

    # --- Notification -------------------------------------------------------

    def notify(self, envelope: ApprovalEnvelope) -> None:
        """Post one approval envelope to the configured Slack channel.

        Raises :class:`SlackPostFailed` on any non-OK response so the
        outbox dispatcher retries with backoff.
        """
        self._post(
            blocks=self._render_blocks(envelope),
            fallback_text=envelope.summary,
            event_type="closegate_approval",
            event_payload={"envelope_id": envelope.envelope_id},
        )

    def _post(
        self,
        *,
        blocks: list[dict[str, Any]],
        fallback_text: str,
        event_type: str,
        event_payload: dict[str, Any],
    ) -> None:
        """Single source of HTTP + Slack-API truth for both notify methods."""
        import os

        # Local import keeps httpx out of cold-path imports for adopters who
        # don't use the Slack notifier.
        import httpx

        token = os.environ.get(self.bot_token_env)
        if not token:
            raise SlackPostFailed(f"{self.bot_token_env} not set; cannot post to Slack")

        payload = {
            "channel": self.channel_id,
            "text": fallback_text,
            "blocks": blocks,
            "metadata": {
                "event_type": event_type,
                "event_payload": event_payload,
            },
        }
        try:
            response = httpx.post(
                _SLACK_POST_URL,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json; charset=utf-8",
                },
                json=payload,
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise SlackPostFailed(f"Slack POST transport failed: {exc}") from exc

        if response.status_code >= 400:
            raise SlackPostFailed(f"Slack returned HTTP {response.status_code}: {response.text}")
        body = response.json()
        if not body.get("ok"):
            # Slack returns 200 OK with `ok: false` for app-level errors
            # (invalid_auth, channel_not_found, ...). Surface the error.
            raise SlackPostFailed(f"Slack chat.postMessage failed: {body.get('error', 'unknown')}")

    def health(self) -> NotifierHealth:
        import os

        if not os.environ.get(self.bot_token_env):
            return NotifierHealth(
                name=self.name,
                healthy=False,
                reason=f"{self.bot_token_env} not set in environment",
            )
        return NotifierHealth(
            name=self.name,
            healthy=True,
            last_success_utc=gate_now_utc(),
        )

    # --- Block Kit message template (production-ready) ---------------------

    def _render_blocks(self, envelope: ApprovalEnvelope) -> list[dict[str, Any]]:
        """Return Slack Block Kit blocks for the envelope.

        Layout: tier badge → summary → policy clause → context fields →
        primary deeplink button.
        """
        tier_emoji = {"T2": ":warning:", "T3": ":rotating_light:"}.get(envelope.tier, ":bell:")
        amount_str = (
            f"{envelope.currency or ''} {envelope.amount}" if envelope.amount is not None else "—"
        ).strip()
        url = f"{self.web_base_url}/approvals/{envelope.envelope_id}"

        blocks: list[dict[str, Any]] = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{tier_emoji} closegate approval needed ({envelope.tier})",
                },
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*{envelope.summary}*"},
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"> {envelope.rule_text}\n> _{envelope.rule_source}_",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Workflow*\n{envelope.workflow}"},
                    {"type": "mrkdwn", "text": f"*Amount*\n{amount_str}"},
                    {"type": "mrkdwn", "text": f"*Requested by*\n`{envelope.requested_by}`"},
                    {
                        "type": "mrkdwn",
                        "text": "*Distinct actor required*\nany ≠ "
                        + ", ".join(f"`{a}`" for a in envelope.requires_distinct_from)
                        if envelope.requires_distinct_from
                        else "*Distinct actor required*\nn/a",
                    },
                ],
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "style": "primary",
                        "text": {
                            "type": "plain_text",
                            "text": "Open in closegate",
                            "emoji": True,
                        },
                        "url": url,
                        "action_id": "open_closegate_envelope",
                    },
                ],
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Envelope `{envelope.envelope_id}` · approval state lives in closegate, not Slack.",
                    },
                ],
            },
        ]
        if envelope.aged_business_days is not None and envelope.aged_business_days > 0:
            blocks.insert(
                2,
                {
                    "type": "context",
                    "elements": [
                        {
                            "type": "mrkdwn",
                            "text": f":hourglass_flowing_sand: Aged *{envelope.aged_business_days} business days* — escalation imminent.",
                        }
                    ],
                },
            )
        return blocks

    # --- Escalation hook (M2.6 routing) -----------------------------------

    def notify_escalation(self, envelope: EscalationEnvelope) -> None:
        """Post an escalation envelope to the configured Slack channel."""
        self._post(
            blocks=self._render_escalation_blocks(envelope),
            fallback_text=(
                f"{envelope.escalated_by} escalated match {envelope.match_id} "
                f"to {envelope.escalated_to or 'any approver'}"
            ),
            event_type="closegate_escalation",
            event_payload={
                "escalation_id": envelope.escalation_id,
                "match_id": envelope.match_id,
            },
        )

    def _render_escalation_blocks(self, envelope: EscalationEnvelope) -> list[dict[str, Any]]:
        """Block Kit message for an escalation envelope.

        Production-ready; mirrors the approval-blocks structure so a
        controller scanning Slack sees the same affordance shape.
        """
        amount_str = (
            f"{envelope.currency or ''} {envelope.amount}" if envelope.amount is not None else "—"
        ).strip()
        url = f"{self.web_base_url}/matches/{envelope.match_id}?escalation={envelope.escalation_id}"
        target = envelope.escalated_to or "any approver"

        return [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": ":mega: closegate manager review requested",
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"`{envelope.escalated_by}` escalated match "
                        f"`{envelope.match_id}` to *{target}*."
                    ),
                },
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"> {envelope.reason}"},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Workflow*\n{envelope.workflow}"},
                    {"type": "mrkdwn", "text": f"*Amount*\n{amount_str}"},
                    {"type": "mrkdwn", "text": f"*Escalated by*\n`{envelope.escalated_by}`"},
                    {"type": "mrkdwn", "text": f"*Awaiting*\n`{target}`"},
                ],
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "style": "primary",
                        "text": {
                            "type": "plain_text",
                            "text": "Open in closegate",
                            "emoji": True,
                        },
                        "url": url,
                        "action_id": "open_closegate_escalation",
                    },
                ],
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Escalation `{envelope.escalation_id}` · resolution lives in closegate, not Slack.",
                    }
                ],
            },
        ]
