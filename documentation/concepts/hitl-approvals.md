---
title: HITL approvals — human-in-the-loop in closegate
description: How closegate routes T2 and T3 actions to humans via approval envelopes — the second layer of the safety model, distinct from the policy gate that triggers it.
---

# HITL approvals

<div class="answer-box" markdown>
**HITL — human-in-the-loop — is the second layer of closegate's safety model.** The first layer (the [policy gate](the-policy-gate.md)) decides *whether* a human is needed; this layer is *how* the human gets the ask. When the gate routes a tool call to T2 or T3, it creates an approval envelope with verbatim rule text, side-by-side data, and required rationale. The originator's call does not block — envelopes are independent records in the `approvals` table.
</div>

This page is the controller-facing version. For the FSM-level lifecycle
see [State machines](state-machines.md); for the auditor's read see
[Audit trail](audit-trail.md).

## What an approval envelope is

When the gate routes a tool call to T2 or T3, it creates an **approval
envelope** — a record in the `approvals` table that:

- References the original action (which tool, which match, which
  amount)
- Carries the verbatim policy rule that triggered the routing
- Records the originator (the actor whose call was routed)
- Has its own state (CREATED → PENDING → APPROVED / REJECTED /
  WITHDRAWN / EXPIRED)
- Surfaces in the UI's approval inbox until resolved

The originator's tool call **does not block** waiting for the envelope.
The agent loop receives a `requires_human_approval=true` response and
moves on; the envelope is independent.

## What the approver sees

Each envelope renders in the inbox with:

| Field | Why it's there |
|---|---|
| Action being approved | "Confirm match MATCH-2026-04-0042" |
| Originator | The actor whose call needs approval (`llm:session-abc123` or `engine:auto-confirm`) |
| Verbatim policy rule | The exact sentence from `policy.yaml` that triggered HITL — not "REASON_CODE_7" |
| Side-by-side data | The match's GL ↔ SL diff with cell-level highlighting |
| Agent reasoning | The LLM's explanation, if it was the originator |
| Required-rationale field | For T2 above-materiality + T3, a non-empty rationale is required |
| Approve / Reject / Escalate buttons | Plus a "withdraw" option for the originator |

The verbatim rule text is the most important UI element. Auditors care
about it; controllers learn the rule by reading it; new team members
build their mental model from it.

## Who can approve

The FSM enforces:

- **Approver ≠ originator** (SoD — `requires_distinct_actor=True`)
- **Approver must be human** (`requires_distinct_human=True`)
- For T3 transitions: **two distinct humans** (the second confirms the first's approval)

LLM and engine actors are structurally excluded from approving — the
FSM `transition()` method raises `TransitionError` if the caller's
actor kind isn't `human`.

## What happens after approval

The approval envelope transitions PENDING → APPROVED. The original
gate-routing path is re-tried with the human's actor; the gate now
allows because:

- The human is a different actor from the originator (SoD passes)
- The human is human-kind (T2 routing satisfied)
- The rationale is present (above-materiality requirement satisfied)

The original action (e.g. `confirm_match`) completes. Two audit rows
land:

- `APPROVAL_GRANTED` (actor: the approver, references the envelope)
- `MATCH_CONFIRMED` or equivalent (actor: the approver, references
  the original record)

The agent's chat loop is notified asynchronously — the approval modal
the human used dismisses and the LLM's next turn sees the resolution.

## What happens after rejection

The approval envelope transitions PENDING → REJECTED. The original
action is **not** re-tried; the originator's tool response stays as
"requires_human_approval, denied". The audit log records the
rejection with the rejector's actor + (recommended) note.

The originator can re-propose with a different rationale, but it's a
new envelope — the rejected one is terminal.

## What happens after expiry

If no human acts on a PENDING envelope within the configured timeout
(default 5 business days, per `aged_exception` and the override-policy
text), the system actor `closegate:sweeper` transitions it to
EXPIRED. An `EXCEPTION_ESCALATED` audit row is written.

The originator's tool response remains as "requires_human_approval,
expired". The originator chooses whether to retry; usually the right
move is `flag_exception` with rationale "approval window expired".

## What happens when the originator withdraws

The originator (and only the originator — `only_originator=True` in
the FSM) can withdraw their own PENDING request. The envelope
transitions PENDING → WITHDRAWN. No human approval was needed; the
originator decided not to proceed.

This is most often used by the LLM when it second-guesses itself
mid-conversation — "actually, that match doesn't look right after
all, withdrawing".

## The approval inbox UI

The Workspace tab shows an inbox view of all PENDING envelopes:

- Filterable by originator, materiality bucket, age, account, and
  free-text search across actor / GL / SL / type
- **Bulk-select for batch operations** (M2.1, shipped): a checkbox on
  each match card, a *Select all* toggle in the header, and a sticky
  bottom action bar that surfaces totals and the *Approve all* /
  *Reject all* / *Clear* buttons
- The batch flow prompts once for rationale (required if any selected
  match is above materiality, or for any reject) and applies it to
  every per-match audit row. The gate evaluates each match
  **independently** — one SoD or materiality block does NOT abort the
  batch; the result modal surfaces approved + needs-HITL + blocked +
  errored counts plus the verbatim policy clause per failed item
- Failed items stay selected so the operator can re-open each one
  individually with the per-match approval modal
- Color-coded: red banner if any envelope is past
  `aged_exception_business_days`; amber banner for multi-tz close
  overlap windows (M2.4, see
  [Multi-timezone close overlap](multi-tz-close-overlap.md))

Mobile responsive — for approver-only roles, an approver can act
from a phone.

## How to handle a flood

If the agent floods the inbox (a misconfigured policy, an outage in
upstream data, or a prompt-injection attack on a vendor invoice), the
right response is **not** to bulk-approve. Instead:

1. Pause the agent: stop the agent service
2. Investigate the flood with `closegate-engine audit query --event-type APPROVAL_REQUIRED --since 1h`
3. Identify the trigger — usually a `policy.yaml` field or a misclassified entry
4. Fix at source; replay the affected period
5. Resume the agent

Bulk-approving without investigation is the most common audit
finding in agent-driven systems. closegate's design makes the
bulk-approve path explicit (one click per envelope) so it's hard to
do accidentally — but a determined operator can still misuse it.

## Where to go next

- [The policy gate](the-policy-gate.md) — the layer above HITL (deciding whether a human is needed)
- [State machines](state-machines.md) — the approval lifecycle FSM
- [Segregation of duties](segregation-of-duties.md) — the rule the approver-distinct-from-originator check enforces
- [Audit trail](audit-trail.md) — what gets recorded across the approval lifecycle
- [Materiality](materiality.md) — when above-materiality kicks envelopes into existence
