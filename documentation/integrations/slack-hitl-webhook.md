---
title: Slack approvals for agent refusals (Incoming Webhook)
description: End-to-end example. An agent is refused by closegate and escalates, the engine outbox posts a Block Kit card to Slack, and a human approves under their own identity.
---

# Slack HITL via Incoming Webhook

Example: [`examples/slack-hitl-webhook`](https://github.com/esploro-group/closegate/tree/main/examples/slack-hitl-webhook).
It needs no extra dependencies.

1. `llm:recon-agent` calls `confirm_match` on an always-human account.
   closegate returns `requires_human_approval` with the verbatim rule.
2. The agent calls `escalate_match(escalated_to="human:controller")`, which
   writes a `MATCH_ESCALATED` audit event and an `escalation.notify`
   outbox row in one transaction.
3. `OutboxWorker` + `NotifierDispatcher` deliver the row through
   `SlackWebhookNotifier`, a subclass of the engine's
   [`SlackNotifier`](slack.md) that keeps its Block Kit templates and
   posts to an Incoming Webhook URL instead of `chat.postMessage`.
4. `human:controller` confirms the match and resolves the escalation in
   their own MCP session. The agent's attempt to resolve it is refused.

```bash
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/... uv run python examples/slack-hitl-webhook/demo.py
uv run python examples/slack-hitl-webhook/smoke_test.py   # local receiver instead of Slack
```

The Slack card is a notification with a deeplink. It isn't an approval
channel. When the gate returns `requires_human_approval`, closegate
doesn't currently enqueue an `approval.notify` outbox row itself; in this
flow the notification comes from the escalation.
