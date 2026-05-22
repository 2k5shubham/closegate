---
title: Integrate Microsoft Teams with closegate for approvals
description: Send closegate T2/T3 approval envelopes to Microsoft Teams via Adaptive Cards 1.5. Incoming Webhook or Graph API delivery with deeplinks to the canonical record.
schema_type: HowTo
---

# Microsoft Teams

<div class="answer-box" markdown>
**Integrate Microsoft Teams with closegate** to deliver T2 / T3
approval envelopes via the
[`TeamsNotifier` scaffold](../for-engineers/extending-closegate.md).
Adaptive Cards 1.5 with a deeplink back to the canonical web record.
**The chat message is a notification, not the state** (see the
[Slack rationale](slack.md#why-no-in-slack-approve-button) — same
argument applies).
</div>

## Two delivery paths

| Path | When to use | Setup effort |
|---|---|---|
| **Incoming Webhook** | Default — single channel, no tenant-admin approval needed for most orgs | 5 min |
| **Microsoft Graph API** | Per-user @-mentions, multi-channel routing, richer telemetry | Tenant-admin + Azure AD app |

Both paths use the same Adaptive Card payload; only the POST destination differs.

## Permissions needed

### Incoming Webhook (recommended for pilot)

- Channel → *Connectors* → *Incoming Webhook* → name "closegate" → upload icon → copy URL
- Store as `TEAMS_WEBHOOK_URL` in your secrets manager
- Tenant-locked: each webhook URL ties to one channel in one team

### Microsoft Graph (recommended for production)

- Azure AD app registration with permission `ChannelMessage.Send`
- Tenant-admin grants the permission once
- Store `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`, `MS_GRAPH_TENANT_ID`

## Cadence

Same outbox-worker pattern as Slack: notifications fire after the gate
transaction commits, retry with exponential backoff, dead-letter after
N attempts.

## Adaptive Card anatomy

| Block | Content |
|---|---|
| **Header** | "closegate approval needed (T2/T3)" — color-coded (Warning / Attention) |
| **Summary** | One-line bold "Approve $X invoice for Y" |
| **Rule text** | Subtle, full-width verbatim policy clause |
| **Rule source** | Subtle, small `policy.yaml#…` pointer |
| **FactSet** | Workflow · Amount · Requested by · Distinct actor required |
| **Aged warning** | Inserted only when `aged_business_days > 0`, color Attention |
| **Footer** | Envelope id + "approval state lives in closegate, not Teams" |
| **Action** | *Open in closegate* — `Action.OpenUrl` (the only action) |

## Wire-up checklist (incoming-webhook path)

- [ ] Webhook connector configured in target Teams channel
- [ ] `TEAMS_WEBHOOK_URL` stored in secrets manager
- [ ] Subclass `TeamsNotifier` and override `notify` per the module docstring
- [ ] Wire into the outbox worker
- [ ] Test on a staging channel first
- [ ] Add health alert

## See also

- [Slack](slack.md) — equivalent scaffold for Slack
- [The policy gate](../concepts/the-policy-gate.md)
- [HITL approvals](../concepts/hitl-approvals.md)
