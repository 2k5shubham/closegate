---
title: Tutorial — approve your first match in closegate
description: A 10-minute closegate tutorial on the HITL approval flow. Learn what information you have, what the gate enforces, and what the audit log captures.
schema_type: HowTo
---

# Tutorial: approve your first match

<div class="answer-box" markdown>
**Approve your first closegate match** in a focused 10-minute
walkthrough on the HITL approval flow. You'll see what information the
Awaiting Review queue surfaces, what the policy gate enforces before
acceptance, and exactly which fields the audit log captures so the
match becomes durable, defensible evidence for your next close.
</div>

Prerequisite: you've completed [Set up your first
reconciliation](set-up-your-first-reconciliation.md) and have `make
demo` running.

## What's in the Awaiting Review queue

The queue shows every match that's in `PROPOSED_MATCH` state and
either:

- Was proposed by the LLM (always requires human confirm), OR
- Is above materiality (requires human confirm even from the engine), OR
- Touches a sensitive account (per `account_sensitivity` in `policy.yaml`)

For each row you see:

| Column | What it tells you |
|---|---|
| GL entry | Account, counterparty, amount, reference |
| SL entry(s) | Same fields for the matched subledger entry/entries |
| Diff | The cells that differ, color-coded by materiality |
| Plain-English summary | "$0.18 difference — likely a bank fee" |
| Source | engine / llm / human |
| Proposed by | Actor ID of the proposer |

## Inspect a match

Click any row to open the **Match Detail** modal. You'll see:

### The diff drawer

Side-by-side rendering of GL ↔ SL with cells highlighted where they
differ. The diff is the most important UI element — your eyes go
straight to the actual variance.

A typical SaaS pack match looks like:

```
GL                            SL
─────────────────────────     ─────────────────────────
Account: 1110                 Account: 1110          ✓
Currency: USD                 Currency: USD          ✓
Amount: 26,106.97             Amount: 26,106.79      ▲ $0.18
Reference: REF-202604-1234    Reference: REF-202604-1234  ✓
Counterparty: Stripe          Counterparty: Stripe   ✓
Timestamp: 2026-04-15T15:30Z  Timestamp: 2026-04-15T21:30Z  ▲ 6h
```

### The agent's reasoning

If the LLM proposed this match, its reasoning appears below the diff:

> "GL-2026-04-0042 is a Stripe payout; SL-2026-04-0042 is the bank
> deposit. The $0.18 difference matches Stripe's standard processing
> fee for a payout in the $20-30k range. Recommended: confirm as
> fuzzy_match."

### The required-rationale field

If the match is above materiality, a non-empty rationale field appears.
The gate refuses confirms above materiality without rationale (the
`MISSING_RATIONALE` clause).

### The verbatim policy text

If the gate has flagged this for HITL, the exact rule from
`policy.yaml` is shown. Not "POLICY_VIOLATION code 7" — the actual
sentence:

> *"Auto-confirm is NEVER permitted for matches above $10,000,
> regardless of match type or confidence."*

Below it, the JSON-pointer source: `matching_spec.json#/constraint_hard_rules/0`.

## What happens when you click Approve

The flow:

1. The web UI calls the agent service's `/approvals/<id>/confirm`
   endpoint with your rationale (if required).
2. The agent service calls the engine MCP `confirm_match` tool, setting
   `X-Actor-Id: human:demo-user` (your actor).
3. The engine's `policy.gate(CONFIRM, ...)` runs the seven checks:
   - State validity: must be `PROPOSED_MATCH` ✓
   - SoD: `human:demo-user` ≠ `engine:v1` ✓
   - Account sensitivity: 1110 isn't in `account_sensitivity` ✓
   - Materiality: check passes (whether it's above or below, the human
     path is allowed; rationale is checked separately)
   - Strategy auto-confirm: human path doesn't gate on this
   - LLM self-confirm prevention: human actor, doesn't apply
   - Rationale: provided if required
4. Gate returns `Allow`.
5. Match transitions `PROPOSED_MATCH → CONFIRMED`.
6. Entries transition to CONFIRMED state.
7. Audit row written: `event_type=MATCH_CONFIRMED`, `actor_id=human:demo-user`,
   `before_state=PROPOSED_MATCH`, `after_state=CONFIRMED`, your rationale.

The whole thing is one SQLite transaction. Either it all happens or
none of it does — there's no partially-confirmed state.

## What happens when you click Reject

Same flow but transition is `PROPOSED_MATCH → REJECTED`. The entries
return to `UNMATCHED` so they can be re-proposed (perhaps differently).

If the rejected match was engine-source (came from the deterministic
pipeline rather than the LLM), the gate **requires** a non-empty
rationale — rejecting an engine match is an override of a deterministic
decision.

## Try the SoD check

Go to the **Advanced tab → MCP Inspector**. Set `X-Actor-Id` to
`engine:v1` (the engine's proposer actor). Pick any PROPOSED_MATCH
match and call `confirm_match`. The actor override only works when
`CLOSEGATE_ENV=dev` (the demo default); in staging and prod the agent
service refuses it with 403 and every call runs as the signed-in user.

You'll get back a `policy_violation` envelope:

```json
{
  "policy_violation": {
    "reason": "SOD_SAME_ACTOR",
    "rule_text": "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it.",
    "rule_source": "matching_spec.json#/constraint_hard_rules/1",
    "actor": "engine:v1"
  }
}
```

The audit log records the attempted violation as a `POLICY_VIOLATION`
event. Even refused calls are evidence.

## Try the materiality check

In the MCP Inspector, set `X-Actor-Id` to `engine:auto-confirm` (a
distinct engine actor — passes SoD). Pick a PROPOSED_MATCH where
`amount_usd > 10000` and call `confirm_match`.

Response:

```json
{
  "requires_human_approval": true,
  "policy_violation": {
    "reason": "MATERIALITY_OVER_THRESHOLD",
    "rule_text": "Auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence.",
    "rule_source": "matching_spec.json#/constraint_hard_rules/0"
  },
  "match": { ... }
}
```

The audit row is `APPROVAL_REQUIRED`, not `POLICY_VIOLATION` — the gate
distinguishes "this needs HITL" from "this is forbidden".

## What an auditor cares about

If your external auditor were sampling this match three years from now,
they'd run:

```sql
SELECT
  ts, actor_id, event_type, before_state, after_state,
  rationale,
  json_extract(payload_json, '$.rule_text') AS rule_text,
  json_extract(payload_json, '$.rule_source') AS rule_source
FROM audit_events
WHERE match_id = 'MATCH-2026-04-0042'
ORDER BY id;
```

And see something like:

```
2026-04-30 09:14 | engine:v1         | MATCH_PROPOSED        | NULL              | PROPOSED_MATCH | NULL
2026-04-30 09:42 | human:alice@co    | MATCH_CONFIRMED       | PROPOSED_MATCH    | CONFIRMED      | "Bank fee variance, normal"
```

Two rows. Two distinct actors. Both timestamps. The override rule
in effect at the time of the confirm. Replay-ready three years later.

## Where to go next

- [Write your first policy rule](write-your-first-policy-rule.md) — customize
- [Materiality](../concepts/materiality.md) — when the threshold fires
- [Segregation of duties](../concepts/segregation-of-duties.md) — the SoD story
- [Audit trail](../concepts/audit-trail.md) — what gets recorded
