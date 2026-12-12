# Slack human-in-the-loop via Incoming Webhook

A complete approval loop built from closegate's own pieces, with no agent
framework:

1. `llm:recon-agent` calls `confirm_match` on a match on account 1030, which
   the policy always routes to a human. closegate returns
   `requires_human_approval` with the verbatim rule.
2. The agent calls `escalate_match(..., escalated_to="human:controller")`.
   The `MATCH_ESCALATED` audit event and an `escalation.notify` outbox row
   are written in one transaction.
3. `OutboxWorker` + `NotifierDispatcher` deliver the row through
   `SlackWebhookNotifier`. It reuses the engine `SlackNotifier`'s Block Kit
   templates and swaps the transport to a Slack Incoming Webhook URL
   (`SLACK_WEBHOOK_URL`). Failed posts raise, so the outbox retries and
   eventually dead-letters.
4. `human:controller` connects under their own identity, finds the escalation
   with `list_pending_escalations`, confirms the match with a rationale, and
   resolves the escalation. The agent's own attempt to resolve it is refused.

The Slack card is only a notification. Its button links back to closegate,
and approving happens there under the approver's identity.

When the gate returns `requires_human_approval`, closegate doesn't write an
`approval.notify` outbox row by itself today. The outbound message in this
example comes from the escalation.

```bash
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/... \
  uv run python examples/slack-hitl-webhook/demo.py

# smoke test: a local HTTP receiver stands in for Slack
uv run python examples/slack-hitl-webhook/smoke_test.py
```
