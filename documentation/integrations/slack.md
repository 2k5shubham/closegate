---
title: Integrate Slack with closegate for approval notifications
description: Send closegate T2/T3 approval envelopes to Slack via Block Kit messages. The chat message is a notification, not the state — deeplinks keep the gate authoritative.
schema_type: HowTo
---

# Slack

<div class="answer-box" markdown>
**Integrate Slack with closegate** to deliver T2 / T3 approval
envelopes via the
[`SlackNotifier` scaffold](../for-engineers/extending-closegate.md).
Block Kit message format with a deeplink back to the canonical web
record. **The chat message is a notification, not the state** — the
gate stays authoritative and Slack does what it's good at.
</div>

## Why no in-Slack approve button

Slack delivers signed interactive payloads, but accepting them as
approvals would make Slack a co-signer of every audit record. That's
bad for SoD (a compromised Slack token can forge envelopes) and worse
for retention (Slack workspaces don't meet 7-year financial-records
retention out of the box). The deeplink keeps the gate authoritative
and lets Slack do what it's good at: notify.

When your controller clicks "Open in closegate," the SoD check fires
in the web UI — same audit chain, same distinct-actor enforcement, no
Slack token in the trust path.

## Permissions needed

- A Slack app at <https://api.slack.com/apps>
- Bot scope: `chat:write` (only)
- Optional: `chat:write.public` if posting to channels the bot isn't a
  member of yet
- Bot user OAuth token (`xoxb-…`) stored as `SLACK_BOT_TOKEN`

## Cadence

Notifications fire from the **outbox worker**, not inside the gate
transaction. This means:

- A Slack outage never blocks an approval envelope from being created
  (the gate transaction commits regardless)
- Failed Slack posts retry with exponential backoff and dead-letter
  after N attempts (configurable in `policy.yaml`)
- Idempotency: re-posts use the envelope id so the same envelope only
  appears once in the channel

## Block Kit message anatomy

Every closegate Slack message has six sections:

1. **Header** — emoji + tier badge (T2 = ⚠️ ; T3 = 🚨)
2. **Summary** — one-line "Approve $X invoice for Y"
3. **Verbatim policy clause** — the rule_text + rule_source from `policy.yaml`
4. **Fields** — workflow, amount, requested_by, distinct-actor requirement
5. **Primary button** — *Open in closegate* deeplink (the only action)
6. **Context footer** — envelope id + "approval state lives in closegate, not Slack"

Aged envelopes (≥1 business day) get an extra context block warning
about imminent escalation.

## Wire-up checklist

- [ ] Slack app created with `chat:write` scope
- [ ] Bot installed to workspace; `xoxb-…` token captured
- [ ] `SLACK_BOT_TOKEN` stored in secrets manager
- [ ] Channel ID identified (right-click channel → *Copy link* → trailing path)
- [ ] Subclass `SlackNotifier` and override `notify` per the module docstring
- [ ] Wire into the outbox worker (`closegate_engine.workers.outbox`)
- [ ] Test on a staging channel first
- [ ] Add health alert: notifier `healthy=False` triggers PagerDuty

## See also

- [Teams](teams.md) — equivalent scaffold for Microsoft Teams
- [The policy gate](../concepts/the-policy-gate.md) — what an envelope is
- [HITL approvals](../concepts/hitl-approvals.md) — the canonical approval flow
