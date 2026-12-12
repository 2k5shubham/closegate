---
title: The approval envelope in closegate HITL workflows
description: How closegate's approval envelope is the single structured artifact that flows through inbox, Slack/Teams notifications, audit log, and the auditor's review packet — one envelope per human decision.
---

# The approval envelope

<div class="answer-box" markdown>
**One envelope equals one human decision.** When closegate's [policy gate](the-policy-gate.md) routes a decision to human review, it doesn't just *block* — it produces a structured approval envelope. The envelope is the single artifact that flows through every part of the system: the in-app inbox, the Slack or Teams notification, the audit log, and the auditor's review packet. Every envelope carries the same shape — verbatim rule text, requester, tier, deeplink — regardless of which workflow produced it.
</div>

## What it is

> **One envelope = one human decision.** A T2 invoice approval is one
> envelope. A T3 payment-run submission is one envelope. A bulk
> approve-10-matches click creates ten envelopes (one per match), each
> independently audit-logged.

Every envelope carries the same shape, regardless of which workflow
produced it:

| Field | What it is |
|---|---|
| `envelope_id` | ULID — the canonical reference everywhere |
| `workflow` | `reconciliation`, `ap_three_way`, `payment_run`, ... |
| `summary` | One-line "Approve $X invoice for Y" — for chat notifications |
| `deeplink_url` | Where the approver clicks to act |
| `rule_text` | **Verbatim** policy clause that triggered HITL |
| `rule_source` | `policy.yaml#…` pointer back to the line in the YAML |
| `tier` | `T2` (single distinct human) or `T3` (dual distinct humans) |
| `requested_by` | The actor who proposed the action |
| `amount`, `currency` | Optional — present when monetary |
| `requires_distinct_from` | List of actors the approver must NOT match |
| `aged_business_days` | Number of business days since envelope creation |
| `created_at_utc` | UTC instant — used by the aged-exception sweeper |

## The principle: chat is a notification, the gate is the state

closegate's design rule for envelopes — written into the
[Slack](../integrations/slack.md) and [Teams](../integrations/teams.md)
notifier scaffolds:

> **Approval state lives in closegate, not in the chat platform.**

Slack and Teams *display* the envelope and offer a deeplink button.
They do **not** accept approvals. When the approver clicks "Open in
closegate," the SoD check fires in the web UI — same audit chain,
same distinct-actor enforcement, no chat token in the trust path.

Why: a compromised Slack token would otherwise be able to forge
approvals against your audit log. The deeplink keeps the trust
boundary at the closegate web surface, where you control authentication.

## Lifecycle

```
              policy gate routes to HITL
                       │
                       ▼
              ┌──────────────────┐
              │ create envelope  │
              │ (atomic transact)│
              │  • write to inbox│
              │  • outbox event  │
              │  • audit row     │
              └────────┬─────────┘
                       │
                       ▼
              outbox worker drains
              ├──► SlackNotifier.notify(envelope)
              ├──► TeamsNotifier.notify(envelope)
              └──► (any custom notifier you register)
                       │
              human opens deeplink
                       │
                       ▼
              web UI: distinct-actor SoD check
                       │
                ┌──────┼──────┐
                ▼      ▼      ▼
              approve reject withdraw
                │      │       │
                ▼      ▼       ▼
              audit  audit   audit
              + state mutation
```

The **outbox pattern** matters: notifiers fire from a separate worker,
not inside the gate's transaction. A Slack outage cannot block
envelope creation. A double-fire is prevented by the envelope-id
idempotency key.

## Where envelopes live in the schema

| Table | Purpose |
|---|---|
| `approvals` | The envelope itself + its current state (PENDING / APPROVED / REJECTED / EXPIRED / WITHDRAWN) |
| `audit_events` | One row per envelope creation + one per state transition; hash-chained, append-only |
| `outbox` | Notifier-side events queued for retry; drained by the background worker |

The approval FSM (declared in
[`closegate_policy.fsm.approval`](../for-engineers/extending-closegate.md))
governs the transitions. Aged envelopes (no terminal state past their
`max_age_business_days`) get swept to `EXPIRED` by the
[aged-exception sweeper](exceptions-and-recovery.md).

## When to surface to chat vs. only the inbox

| Context | Recommended channel |
|---|---|
| Routine T2 above-materiality match | Inbox — most controllers batch-review during close week |
| Any T3 (payment submission, period-close lock) | Inbox **and** Slack/Teams DM to the named approver |
| Any envelope older than 1 BACS / Fed business day | Inbox **and** Slack channel (with the aged warning block) |
| `VENDOR_BANK_CHANGE` outcome | Inbox **and** Slack channel **and** SMS (out-of-band per [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)) |

The cadence is configurable in `policy.yaml`:

```yaml
approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"
  notify_channels:
    T2: ["inbox"]
    T3: ["inbox", "slack"]
    aged: ["inbox", "slack"]
    bank_change: ["inbox", "slack", "sms"]
```

## Building your own notifier

Any class implementing the [`ApprovalNotifier` Protocol](../for-engineers/extending-closegate.md)
can be registered with the outbox worker. The shipped scaffolds —
Slack and Teams — are the canonical patterns. Other channels
(PagerDuty, OpsGenie, email-via-Postmark, in-app push) follow the
same shape:

```python
from closegate_engine.notifiers import ApprovalEnvelope, ApprovalNotifier, NotifierHealth

class MyPagerDuty:
    name = "pagerduty"
    def notify(self, envelope: ApprovalEnvelope) -> None: ...
    def health(self) -> NotifierHealth: ...

assert isinstance(MyPagerDuty(), ApprovalNotifier)
```

See the [SlackNotifier scaffold](https://github.com/esploro-group/closegate/blob/main/packages/closegate_engine/src/closegate_engine/notifiers/slack.py)
for a fully-commented reference.

## See also

- [The policy gate](the-policy-gate.md) — what produces envelopes
- [HITL approvals](hitl-approvals.md) — operator-side flow
- [Segregation of duties](segregation-of-duties.md) — why distinct
  actors are enforced at every approval step
- [Audit trail](audit-trail.md) — what gets recorded per envelope
- [Slack integration](../integrations/slack.md) /
  [Teams integration](../integrations/teams.md) — chat-side notifiers
