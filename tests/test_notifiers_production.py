"""Tests for the M4.1 / M4.2 working Slack + Teams notifiers.

Pin both happy-path POSTs and the error surfaces (transport error, HTTP
4xx/5xx, Slack `ok: false`). Uses httpx.MockTransport so no real network
goes out and no respx dep is needed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx
import pytest

from closegate_engine.notifiers import (
    ApprovalEnvelope,
    EscalationEnvelope,
    SlackNotifier,
    TeamsNotifier,
)
from closegate_engine.notifiers.slack import SlackPostFailed
from closegate_engine.notifiers.teams import TeamsPostFailed


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _approval(**overrides) -> ApprovalEnvelope:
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
        created_at_utc=datetime(2026, 5, 17, 14, 30, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return ApprovalEnvelope(**base)


def _escalation(**overrides) -> EscalationEnvelope:
    base = dict(
        escalation_id="01HX2K8AY7M3KJTBNT5RGD0FZA",
        match_id="01HX2K8MATCH",
        workflow="reconciliation",
        escalated_by="human:alice",
        escalated_to="human:bob",
        reason="amount unusual for this vendor",
        deeplink_url="/matches/01HX2K8MATCH?escalation=01HX2K8AY7M3KJTBNT5RGD0FZA",
        amount=Decimal("42000.00"),
        currency="USD",
    )
    base.update(overrides)
    return EscalationEnvelope(**base)


@pytest.fixture
def slack_env(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")


@pytest.fixture
def teams_env(monkeypatch):
    monkeypatch.setenv("TEAMS_WEBHOOK_URL", "https://example.webhook.office.com/test")


def _mock_httpx(monkeypatch, handler):
    """Swap httpx.post for one that uses a MockTransport via Client."""
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)

    def _post(url, **kwargs):
        return client.post(url, **kwargs)

    monkeypatch.setattr("httpx.post", _post)


# ---------------------------------------------------------------------------
# Slack happy paths
# ---------------------------------------------------------------------------


def test_slack_notify_posts_with_token_and_block_kit(slack_env, monkeypatch):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = request.read()
        return httpx.Response(200, json={"ok": True, "ts": "1700000000.000100"})

    _mock_httpx(monkeypatch, handler)

    SlackNotifier(channel_id="C123", web_base_url="https://app.example.com").notify(
        _approval()
    )

    assert captured["url"] == "https://slack.com/api/chat.postMessage"
    assert captured["auth"] == "Bearer xoxb-test-token"

    import json
    body = json.loads(captured["body"])
    assert body["channel"] == "C123"
    assert body["text"]  # fallback for non-Block clients
    assert any(b["type"] == "header" for b in body["blocks"])
    assert body["metadata"]["event_type"] == "closegate_approval"
    assert body["metadata"]["event_payload"]["envelope_id"]


def test_slack_notify_escalation_posts_with_escalation_metadata(slack_env, monkeypatch):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.read()
        return httpx.Response(200, json={"ok": True})

    _mock_httpx(monkeypatch, handler)

    SlackNotifier(channel_id="C123", web_base_url="https://app.example.com").notify_escalation(
        _escalation()
    )

    import json
    body = json.loads(captured["body"])
    assert body["metadata"]["event_type"] == "closegate_escalation"
    assert body["metadata"]["event_payload"]["escalation_id"]
    assert body["metadata"]["event_payload"]["match_id"]


# ---------------------------------------------------------------------------
# Slack error surfaces
# ---------------------------------------------------------------------------


def test_slack_raises_when_token_missing(monkeypatch):
    monkeypatch.delenv("SLACK_BOT_TOKEN", raising=False)
    with pytest.raises(SlackPostFailed, match="SLACK_BOT_TOKEN not set"):
        SlackNotifier(channel_id="C", web_base_url="https://a.b").notify(_approval())


def test_slack_raises_on_http_4xx(slack_env, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid_token")

    _mock_httpx(monkeypatch, handler)
    with pytest.raises(SlackPostFailed, match="HTTP 401"):
        SlackNotifier(channel_id="C", web_base_url="https://a.b").notify(_approval())


def test_slack_raises_on_app_level_error(slack_env, monkeypatch):
    """Slack returns 200 OK with `ok: false` for app-level errors."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": False, "error": "channel_not_found"})

    _mock_httpx(monkeypatch, handler)
    with pytest.raises(SlackPostFailed, match="channel_not_found"):
        SlackNotifier(channel_id="C", web_base_url="https://a.b").notify(_approval())


def test_slack_raises_on_transport_error(slack_env, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("DNS lookup failed")

    _mock_httpx(monkeypatch, handler)
    with pytest.raises(SlackPostFailed, match="transport failed"):
        SlackNotifier(channel_id="C", web_base_url="https://a.b").notify(_approval())


# ---------------------------------------------------------------------------
# Teams happy paths
# ---------------------------------------------------------------------------


def test_teams_notify_posts_adaptive_card_to_webhook(teams_env, monkeypatch):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.read()
        return httpx.Response(200, text="1")

    _mock_httpx(monkeypatch, handler)

    TeamsNotifier(web_base_url="https://app.example.com").notify(_approval())

    assert captured["url"] == "https://example.webhook.office.com/test"

    import json
    body = json.loads(captured["body"])
    assert body["type"] == "message"
    card = body["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard"
    assert card["version"] == "1.5"


def test_teams_notify_escalation_posts_escalation_card(teams_env, monkeypatch):
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.read()
        return httpx.Response(200, text="1")

    _mock_httpx(monkeypatch, handler)

    TeamsNotifier(web_base_url="https://app.example.com").notify_escalation(
        _escalation()
    )

    import json
    body = json.loads(captured["body"])
    card = body["attachments"][0]["content"]
    action = card["actions"][0]
    assert action["type"] == "Action.OpenUrl"
    assert "escalation=" in action["url"]


# ---------------------------------------------------------------------------
# Teams error surfaces
# ---------------------------------------------------------------------------


def test_teams_raises_when_webhook_missing(monkeypatch):
    monkeypatch.delenv("TEAMS_WEBHOOK_URL", raising=False)
    with pytest.raises(TeamsPostFailed, match="TEAMS_WEBHOOK_URL not set"):
        TeamsNotifier(web_base_url="https://a.b").notify(_approval())


def test_teams_raises_on_http_5xx(teams_env, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    _mock_httpx(monkeypatch, handler)
    with pytest.raises(TeamsPostFailed, match="HTTP 503"):
        TeamsNotifier(web_base_url="https://a.b").notify(_approval())


def test_teams_raises_on_transport_error(teams_env, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("upstream timeout")

    _mock_httpx(monkeypatch, handler)
    with pytest.raises(TeamsPostFailed, match="transport failed"):
        TeamsNotifier(web_base_url="https://a.b").notify(_approval())


# ---------------------------------------------------------------------------
# Cross-cutting — dispatcher integration
# ---------------------------------------------------------------------------


def test_dispatcher_routes_escalation_to_real_slack_notifier(slack_env, monkeypatch):
    """End-to-end: outbox event → dispatcher → Slack POST."""
    from closegate_engine.notifiers import (
        ESCALATION_NOTIFY_EVENT,
        NotifierDispatcher,
        escalation_to_payload,
    )

    seen: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.read())
        return httpx.Response(200, json={"ok": True})

    _mock_httpx(monkeypatch, handler)

    dispatcher = NotifierDispatcher(notifiers=[
        SlackNotifier(channel_id="C", web_base_url="https://a.b"),
    ])
    dispatcher(ESCALATION_NOTIFY_EVENT, escalation_to_payload(_escalation()))

    assert len(seen) == 1
    import json
    body = json.loads(seen[0])
    assert body["metadata"]["event_type"] == "closegate_escalation"
