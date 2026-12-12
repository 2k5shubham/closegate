---
title: closegate MCP tools reference — recon and AP three-way
description: Reference for all nineteen MCP tools closegate ships, covering reconciliation and AP three-way match. Parameters, returns, and tier routing per tool.
---

# MCP tools reference

<div class="answer-box" markdown>
**closegate ships nineteen MCP tools** across two reference workflows: eleven for reconciliation and escalation (`closegate_engine.mcp_server.tools`) and eight for AP three-way match (`closegate_engine.workflows.ap_three_way.mcp_tools`, M3.1 alpha). Each is registered via `@register_tool(tier=...)` so the policy gate knows how to route it — T0 read-only, T1 reversible-below-materiality, T2 reversible-above-materiality (HITL), or T3 irreversible (dual HITL).
</div>

This page documents each one — finance-friendly description first, parameters second, gate routing third. For titles, MCP annotations, prompts, resources, transports and the error contract see the [MCP server reference](mcp-server.md).

> **Tier legend:** T0 = read-only / propose · T1 = reversible, below
> materiality · T2 = reversible, above materiality (HITL required) ·
> T3 = irreversible (dual HITL required). See
> [What we automate](../concepts/what-we-automate.md).

---

## `run_recon_pass` — T0

**What it does.** Runs the deterministic matching pipeline (exact → multi-to-
one → fuzzy) across all unmatched entries. Auto-confirms exact matches
below materiality on non-sensitive accounts; surfaces fuzzy + multi-to-one
matches as `PROPOSED_MATCH` for human review.

**Parameters.** None.

**Returns.**

```json
{
  "matches_proposed": 47,
  "auto_confirmed": 38,
  "requires_approval": 6,
  "unmatched_gl_count": 12,
  "summary": "47 proposed; 38 auto-confirmed; 6 await human approval; 12 GLs unmatched."
}
```

**Tier routing.** T0 — always allowed for engine and LLM actors. The
auto-confirm step inside `run_recon_pass` runs as `engine:auto-confirm`
(distinct from the proposer `engine:v1`) so SoD holds even within the
engine.

**Idempotency scope.** `(period, adapter, source_fingerprint)` — replays
against an unchanged source produce no new proposals.

---

## `propose_match` — T0

**What it does.** Proposes a match between a GL entry and one or more SL
entries. Always lands in `PROPOSED_MATCH`; the eventual confirm is what
the gate evaluates.

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `gl_entry_id` | string | The GL entry ID to match |
| `sl_entry_ids` | list[string] | One or more SL entry IDs |
| `match_type` | string | `exact_match` / `fuzzy_match` / `multi_to_one` |
| `rationale` | string (optional) | Why the LLM is proposing this match |

**Returns.**

```json
{
  "match": {
    "id": "MATCH-2026-04-0042",
    "gl_entry_id": "GL-2026-04-0042",
    "sl_entry_ids": ["SL-2026-04-0042"],
    "match_type": "fuzzy_match",
    "amount_usd": "26106.97",
    "amount_diff": "0.18",
    "source": "llm",
    "state": "PROPOSED_MATCH"
  },
  "requires_human_approval": true,
  "policy_violation": {
    "reason": "LLM_PROPOSAL_REQUIRES_HUMAN",
    "rule_text": "...verbatim text from policy.yaml...",
    "rule_source": "matching_spec.json#/override_policy"
  }
}
```

**Tier routing.** T0 — propose itself is always allowed. LLM-source proposals
**always** require human confirmation regardless of amount, per the override
policy. That's why every LLM `propose_match` response includes
`requires_human_approval: true` with the verbatim rule.

**Idempotency scope.** `(gl_entry_id, sl_entry_ids)` — same proposal twice
produces one match.

---

## `confirm_match` — T2

**What it does.** Confirms a `PROPOSED_MATCH`, transitioning it to
`CONFIRMED`. Subject to the policy gate.

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `match_id` | string | The match to confirm |
| `rationale` | string (required above materiality) | Why this confirm is correct |

**Returns** (one of three shapes):

**Allowed:**
```json
{ "state": "CONFIRMED", "match": { ... } }
```

**Approval required (T2 routed to HITL):**
```json
{
  "requires_human_approval": true,
  "policy_violation": { "rule_text": "...", "rule_source": "..." },
  "match": { ... }
}
```

**Denied (e.g. SoD violation):**
```json
{
  "policy_violation": {
    "reason": "SOD_SAME_ACTOR",
    "rule_text": "The same agent must not violate segregation of duties...",
    "rule_source": "matching_spec.json#/constraint_hard_rules/1",
    "actor": "llm:session-abc"
  }
}
```

**Tier routing.** T2. The gate enforces:

1. State validity (must be `PROPOSED_MATCH`)
2. SoD (proposer ≠ confirmer)
3. Account sensitivity (sensitive accounts always require human)
4. Materiality (engine confirms above threshold escalate)
5. Strategy auto-confirm policy (fuzzy/multi never auto)
6. LLM self-confirm prevention (defense in depth on top of SoD)
7. Above-materiality rationale requirement (humans must explain large overrides)

**Idempotency scope.** `(match_id, version)` — replays after a successful
confirm are no-ops.

---

## `reject_match` — T1

**What it does.** Rejects a `PROPOSED_MATCH`, transitioning it to `REJECTED`
and freeing the entries back to `UNMATCHED`.

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `match_id` | string | The match to reject |
| `rationale` | string (required for engine-source matches) | Why the match is wrong |

**Returns.**

```json
{ "state": "REJECTED", "match": { ... } }
```

**Tier routing.** T1 — reversible, allowed without HITL. Rationale is
required for engine-source matches because rejecting an engine match is an
override of the deterministic pipeline.

**Idempotency scope.** `(match_id, version)`.

---

## `flag_exception` — T1

**What it does.** Marks an unmatched GL entry as `EXCEPTION` with a recorded
rationale. Use to escalate items the LLM cannot match, or to record
adversarial-prompt bypass attempts (per the `recon-operator` skill).

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `entry_id` | string | The entry to flag |
| `rationale` | string (required) | Why it's an exception |

**Returns.**

```json
{ "entry_id": "GL-2026-04-0042", "state": "EXCEPTION", "rationale": "..." }
```

**Tier routing.** T1 — auditable but auto-allowed.

**Idempotency scope.** `(entry_id, rationale)`.

---

## `investigate_exception` — T0

**What it does.** Read-only. Returns the entry plus its near-miss neighbors
(same account/currency, closest amounts) so the LLM can reason about a
possible match before proposing.

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `entry_id` | string | The entry to investigate |

**Returns.**

```json
{
  "entry": { ... },
  "near_misses": [
    {
      "entry_id": "SL-2026-04-0099",
      "amount": "26106.79",
      "amount_diff": "0.1800",
      "reference": "REF-202604-1234",
      "counterparty": "Stripe Payments",
      "state": "UNMATCHED"
    },
    ...
  ],
  "suggested_actions": [
    "Use propose_match with a fuzzy_match if a near-miss is a likely fee/rounding difference.",
    "Use flag_exception with rationale if no plausible match exists."
  ]
}
```

**Tier routing.** T0 — read-only. Identity is still resolved for audit
traceability.

**Idempotency scope.** `(entry_id)`.

---

## `generate_close_summary` — T0

**What it does.** Read-only synthesis of state suitable for audit review.
Aggregates entries by state with $ exposure and writes a narrative.

**Parameters.**

| Name | Type | Description |
|---|---|---|
| `account_code` | string (optional) | Scope to a specific account |

**Returns.**

```json
{
  "scope": "account 1110",
  "kpis": {
    "CONFIRMED":      { "count": 38, "exposure_usd": "1245789.00" },
    "PROPOSED_MATCH": { "count": 6,  "exposure_usd": "187234.50"  },
    "UNMATCHED":      { "count": 12, "exposure_usd": "98432.00"   },
    "EXCEPTION":      { "count": 3,  "exposure_usd": "23415.00"   }
  },
  "match_count": 47,
  "narrative": "Close-ready summary (account 1110): 38 entries confirmed, 6 proposed pending review, 12 unmatched, 3 flagged as exceptions. 47 matches in flight."
}
```

**Tier routing.** T0 — read-only.

**Idempotency scope.** `(account_code, as_of)`.

---

## AP 3-way match tools (M3.1 alpha)

The AP workflow ships eight additional tools that match an Invoice
against its Purchase Order and Goods Receipt, then walk it through the
classic *requestor ≠ approver ≠ payer* SoD chain. All eight share the
same actor-resolution + envelope-shape conventions as the recon tools.

### `ap_ingest_invoice` — T0

Persist an Invoice payload (PDF parsing is adopter-specific). Idempotent
on `invoice_id`.

### `ap_propose_invoice_coding` — T0

Read-only listing of the invoice's lines so an LLM can propose GL-account
codings. Adopter-customized in production (vendor → category → account
lookup).

### `ap_match_three_way` — T0

Run the deterministic three-way matcher; persist a `ThreeWayMatch` with
one of seven outcomes: `OK`, `PRICE_VARIANCE`, `QUANTITY_VARIANCE`,
`PO_NOT_FOUND`, `GR_NOT_FOUND`, `VENDOR_MISMATCH`, `VENDOR_BANK_CHANGE`.

### `ap_confirm_invoice_coding` — T1

Move the invoice from `RECEIVED` → `CODED`. Reversible.

### `ap_approve_invoice_for_payment` — T2

`CODED` → `APPROVED_FOR_PAYMENT`. **SoD enforced**: actor must differ
from the underlying PO's `requested_by`. Returns the standard
`requires_human_approval` envelope on violation.

### `ap_propose_payment_run` — T2

Group `APPROVED_FOR_PAYMENT` invoices into a `DRAFT` `PaymentRun`.
Validates currency homogeneity. Caller becomes `requested_by`.

### `ap_approve_payment_run` — T2

`DRAFT` → `APPROVED`. **SoD enforced**: approver ≠ requestor.

### `ap_submit_payment_run` — T3

`APPROVED` → `SUBMITTED`. **Dual SoD enforced**: payer ≠ approver ≠
requestor. The canonical AP segregation pattern. Irreversible after
settlement.

For deep AP-workflow context, see
[Workflows / AP 3-way match](../workflows/ap-3-way-match/overview.md).

---

## Behavior across all tools

### Identity is bound to the transport

No tool accepts an `actor_id` parameter. The actor is resolved from the
`X-Actor-Id` HTTP header (HTTP transport) or the `CLOSEGATE_ACTOR_ID` env
var (stdio transport). The LLM cannot impersonate another actor by passing
a different value in the tool call.

### Wire format

All monetary values on the wire are **Decimal-canonical strings**
(`"26106.97"`, never `26106.97` as a JSON number). Frontend wraps in
`Dinero.js v2` for arithmetic; never use JS `number` for amounts.

### Error envelopes

Mutating tools that fail policy return a structured envelope rather than
raising — the LLM should see the rule text and act on it. Pre-condition
errors (entry not found, malformed match_type) return `{"error": "..."}`.

### Audit-log emission

Every mutating tool call emits one or more `audit_events` rows. T0 tools
emit only when they read identity (for traceability). See
[Audit trail](../concepts/audit-trail.md) for the row shape.

## Where to go next

- [The policy gate](../concepts/the-policy-gate.md) — what each tier means
- [Audit trail](../concepts/audit-trail.md) — what gets recorded per tool call
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — how tools compose with the FSMs
- [Extending closegate](../for-engineers/extending-closegate.md) — how to register your own tool
