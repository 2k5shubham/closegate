"""Slack Incoming-Webhook transport for closegate's SlackNotifier.

``closegate_engine.notifiers.SlackNotifier`` renders production Block Kit
cards and posts them with a bot token to ``chat.postMessage``. Many teams
would rather start with an Incoming Webhook URL (no bot install, one
channel). This subclass keeps the engine's card templates and swaps only
the transport: it POSTs ``{"text", "blocks"}`` to a webhook URL.

The URL comes from ``SLACK_WEBHOOK_URL`` at call time. Any HTTP endpoint
that accepts JSON works, which is how the smoke test captures messages
locally without Slack.

Like the engine notifier, the message is a notification, not the
approval: its button deeplinks to the closegate record, where the
distinct-actor SoD check runs. A click in Slack never approves anything.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from closegate_engine.notifiers import SlackNotifier
from closegate_engine.notifiers.base import NotifierHealth
from closegate_engine.notifiers.slack import SlackPostFailed


class SlackWebhookNotifier(SlackNotifier):
    name = "slack-webhook"

    def __init__(
        self,
        *,
        web_base_url: str,
        webhook_url_env: str = "SLACK_WEBHOOK_URL",
        timeout_seconds: float = 10.0,
    ):
        # channel_id is unused: an Incoming Webhook is bound to one channel.
        super().__init__(
            channel_id="(incoming-webhook)",
            web_base_url=web_base_url,
            timeout_seconds=timeout_seconds,
        )
        self.webhook_url_env = webhook_url_env

    def _post(
        self,
        *,
        blocks: list[dict[str, Any]],
        fallback_text: str,
        event_type: str,
        event_payload: dict[str, Any],
    ) -> None:
        url = os.environ.get(self.webhook_url_env)
        if not url:
            raise SlackPostFailed(f"{self.webhook_url_env} not set; cannot post to Slack")
        try:
            response = httpx.post(
                url,
                json={"text": fallback_text, "blocks": blocks},
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError as exc:
            # Raising makes the outbox worker retry with backoff, then dead-letter.
            raise SlackPostFailed(f"webhook POST failed: {exc}") from exc
        if response.status_code >= 400:
            raise SlackPostFailed(f"webhook returned HTTP {response.status_code}: {response.text}")

    def health(self) -> NotifierHealth:
        ok = bool(os.environ.get(self.webhook_url_env))
        return NotifierHealth(
            name=self.name,
            healthy=ok,
            reason=None if ok else f"{self.webhook_url_env} not set in environment",
        )
