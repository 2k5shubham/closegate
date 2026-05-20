"""Tests for the M4 approval-notifier scaffolds (Slack, Teams).

Pin Protocol conformance, the Block Kit / Adaptive Card structure, and
the security-critical "deeplink, never act" pattern. Drift-guards
that catch regressions if a Block Kit field shape changes upstream.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from closegate_engine.notifiers import (
    ApprovalEnvelope,
    ApprovalNotifier,
    NotifierHealth,
    SlackNotifier,
    TeamsNotifier,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _envelope(**overrides) -> ApprovalEnvelope:
    base = dict(
        envelope_id="01HX2K8AY7M3KJTBNT5RGD0FZA",
        workflow="ap_three_way",
        summary="Approve $42,000 invoice INV-2026-04-117 for Acme Cloud",
        deeplink_url="/approvals/01HX2K8AY7M3KJTBNT5RGD0FZA",
        rule_text="Auto-confirm is NEVER permitted for matches above $10,000.",
        rule_source="policy.yaml#constraint_hard_rules.0",
        tier="T2",
        requested_by="human:alice",
        amount=Decimal("42000.00"),
        currency="USD",
        requires_distinct_from=["human:alice"],
        created_at_utc=datetime(2026, 5, 15, 14, 30, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return ApprovalEnvelope(**base)


def _adapters() -> list[tuple[str, ApprovalNotifier]]:
    return [
        ("slack", SlackNotifier(channel_id="C12345", web_base_url="https://app.example.com")),
        ("teams", TeamsNotifier(web_base_url="https://app.example.com")),
    ]


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name,notifier", _adapters())
def test_notifier_satisfies_protocol(name: str, notifier):
    assert isinstance(notifier, ApprovalNotifier)


@pytest.mark.parametrize("name,notifier", _adapters())
def test_notify_raises_when_credentials_missing(name: str, notifier, monkeypatch):
    """M4.1/M4.2 promoted these from NotImplementedError stubs to real POSTs.

    Without credentials the notifier raises a notifier-specific error
    (SlackPostFailed / TeamsPostFailed) so the outbox dispatcher retries.
    """
    for var in ("SLACK_BOT_TOKEN", "TEAMS_WEBHOOK_URL"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(RuntimeError) as exc_info:
        notifier.notify(_envelope())
    msg = str(exc_info.value)
    assert "not set" in msg.lower()


@pytest.mark.parametrize("name,notifier", _adapters())
def test_health_reports_unhealthy_without_credentials(name, notifier, monkeypatch):
    for var in ("SLACK_BOT_TOKEN", "TEAMS_WEBHOOK_URL"):
        monkeypatch.delenv(var, raising=False)
    h = notifier.health()
    assert isinstance(h, NotifierHealth)
    assert h.healthy is False
    assert h.reason


# ---------------------------------------------------------------------------
# Slack Block Kit structural pin
# ---------------------------------------------------------------------------


def test_slack_blocks_include_header_summary_and_deeplink():
    n = SlackNotifier(channel_id="C123", web_base_url="https://app.example.com/")
    env = _envelope()
    blocks = n._render_blocks(env)
    types = [b["type"] for b in blocks]
    assert types[0] == "header"
    assert "section" in types
    assert "actions" in types
    actions_block = next(b for b in blocks if b["type"] == "actions")
    button = actions_block["elements"][0]
    assert button["url"].endswith(f"/approvals/{env.envelope_id}")
    assert button["url"].startswith("https://app.example.com")
    assert button["style"] == "primary"


def test_slack_blocks_quote_verbatim_rule_text():
    """The verbatim policy clause + source must appear in the message."""
    n = SlackNotifier(channel_id="C123", web_base_url="https://app.example.com")
    env = _envelope()
    blocks = n._render_blocks(env)
    body = " ".join(
        b.get("text", {}).get("text", "")
        for b in blocks
        if b.get("type") == "section"
    )
    assert env.rule_text in body
    assert env.rule_source in body


def test_slack_t3_uses_alarm_emoji():
    n = SlackNotifier(channel_id="C123", web_base_url="https://app.example.com")
    blocks = n._render_blocks(_envelope(tier="T3"))
    header = blocks[0]["text"]["text"]
    assert "T3" in header
    assert ":rotating_light:" in header


def test_slack_aged_envelope_inserts_warning_block():
    n = SlackNotifier(channel_id="C123", web_base_url="https://app.example.com")
    blocks = n._render_blocks(_envelope(aged_business_days=7))
    flat = "".join(
        e.get("text", "")
        for b in blocks if b["type"] == "context"
        for e in b.get("elements", [])
    )
    assert "Aged" in flat
    assert "7 business days" in flat


def test_slack_envelope_id_appears_in_context_footer():
    """Operators must be able to grep an audit-log id back to the message."""
    n = SlackNotifier(channel_id="C123", web_base_url="https://app.example.com")
    env = _envelope()
    blocks = n._render_blocks(env)
    context_text = "".join(
        e.get("text", "")
        for b in blocks if b["type"] == "context"
        for e in b.get("elements", [])
    )
    assert env.envelope_id in context_text


# ---------------------------------------------------------------------------
# Teams Adaptive Card structural pin
# ---------------------------------------------------------------------------


def test_teams_card_is_valid_adaptive_envelope():
    n = TeamsNotifier(web_base_url="https://app.example.com/")
    env = _envelope()
    payload = n._render_adaptive_card(env)
    assert payload["type"] == "message"
    card = payload["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard"
    assert card["version"] == "1.5"
    assert any(item["type"] == "FactSet" for item in card["body"])


def test_teams_card_action_deeplinks_to_envelope():
    n = TeamsNotifier(web_base_url="https://app.example.com")
    env = _envelope()
    card = n._render_adaptive_card(env)["attachments"][0]["content"]
    action = card["actions"][0]
    assert action["type"] == "Action.OpenUrl"
    assert action["url"].endswith(f"/approvals/{env.envelope_id}")


def test_teams_card_quotes_verbatim_rule_text():
    n = TeamsNotifier(web_base_url="https://app.example.com")
    env = _envelope()
    card = n._render_adaptive_card(env)["attachments"][0]["content"]
    body_text = " ".join(
        item.get("text", "") for item in card["body"] if item.get("type") == "TextBlock"
    )
    assert env.rule_text in body_text
    assert env.rule_source in body_text


def test_teams_t3_uses_attention_color():
    n = TeamsNotifier(web_base_url="https://app.example.com")
    card = n._render_adaptive_card(_envelope(tier="T3"))["attachments"][0]["content"]
    header = card["body"][0]
    assert header["color"] == "Attention"


def test_teams_aged_envelope_inserts_warning():
    n = TeamsNotifier(web_base_url="https://app.example.com")
    card = n._render_adaptive_card(_envelope(aged_business_days=12))["attachments"][0]["content"]
    aged_blocks = [
        item for item in card["body"]
        if item.get("type") == "TextBlock" and "Aged" in item.get("text", "")
    ]
    assert aged_blocks
    assert aged_blocks[0]["color"] == "Attention"


# ---------------------------------------------------------------------------
# Cross-notifier security invariant
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name,notifier", _adapters())
def test_notifier_does_not_expose_approve_action(name, notifier):
    """SECURITY: approval state must live in closegate, not the chat platform.

    Neither notifier should render an action that purports to approve
    or reject the envelope from inside the chat — the only allowed
    action is a deeplink back to the canonical web record.
    """
    if name == "slack":
        blocks = notifier._render_blocks(_envelope())
        actions = [b for b in blocks if b["type"] == "actions"]
        for a in actions:
            for el in a["elements"]:
                # Must be an OpenUrl-equivalent. Reject anything with a
                # `value` field (Block Kit's submit-style action signal).
                assert "url" in el, (
                    f"Slack notifier must use deeplink only — got {el!r}"
                )
                assert "value" not in el, (
                    f"Slack notifier must NOT expose submit-style actions"
                )
    else:  # teams
        card = notifier._render_adaptive_card(_envelope())["attachments"][0]["content"]
        for action in card.get("actions", []):
            assert action["type"] == "Action.OpenUrl", (
                f"Teams notifier must use Action.OpenUrl only — got {action['type']!r}"
            )
            assert "data" not in action, (
                f"Teams notifier must NOT expose Action.Submit data"
            )
