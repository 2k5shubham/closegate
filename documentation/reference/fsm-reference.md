---
title: closegate FSM reference — every state machine enumerated
description: Auditor-grade reference for closegate's seven declarative state machines. Every state, transition, tier, and identity-flag invariant in one page.
---

# FSM reference

<div class="answer-box" markdown>
**closegate ships seven declarative state machines** covering reconciliation matches, periods, approvals, AP three-way matching, and related lifecycles. Every state, transition, and identity-flag invariant is enumerated here for auditors and engineers — including tier routing (T0 read-only through T3 dual-HITL) and runtime checks like `requires_distinct_human` and `system_only`. The conceptual mental model lives in [State machines](../concepts/state-machines.md).
</div>

This page is the auditor-and-engineer reference.

## Tier legend

| Tier | Meaning |
|---|---|
| T0 | Read-only / propose. Always auto. |
| T1 | Reversible, below materiality. Auto with audit. |
| T2 | Reversible, above materiality. HITL required. |
| T3 | Irreversible. Dual HITL required. |

## Identity-flag legend

| Flag | What the FSM enforces at runtime |
|---|---|
| `requires_distinct_actor` | Caller's actor ID must differ from the previous actor on the source state |
| `requires_distinct_human` | Caller must be `kind=human`, AND must differ from the previous actor |
| `system_only` | Only system actors (closegate's sweepers) can fire |
| `only_originator` | Only the actor that created the record can fire |

---

## `match` FSM

Tracks one reconciliation match through its lifecycle.

**States:** UNMATCHED, PROPOSED_MATCH, CONFIRMED, REJECTED, EXCEPTION
**Terminal:** CONFIRMED, REJECTED

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| UNMATCHED → PROPOSED_MATCH | `propose` | T0 | — | Engine or LLM proposes |
| PROPOSED_MATCH → CONFIRMED | `confirm` | T2 | `requires_distinct_actor` | The defining SoD check |
| PROPOSED_MATCH → REJECTED | `reject` | T1 | — | Reversible (entry returns to UNMATCHED) |
| PROPOSED_MATCH → EXCEPTION | `flag_exception` | T1 | — | Escalate proposal to exception |
| EXCEPTION → PROPOSED_MATCH | `investigate_repropose` | T0 | — | Re-propose with new evidence |
| EXCEPTION → CONFIRMED | `resolve_dual` | T3 | `requires_distinct_human` | Force-confirm under dual approval |
| EXCEPTION → REJECTED | `dismiss_with_note` | T1 | — | Dismiss as false positive |

---

## `approval` FSM

Tracks one HITL approval envelope.

**States:** CREATED, PENDING, APPROVED, REJECTED, WITHDRAWN, EXPIRED
**Terminal:** APPROVED, REJECTED, WITHDRAWN, EXPIRED
**Default expiry:** 5 business days

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| CREATED → PENDING | `submit` | T0 | — | Engine surfaces the envelope |
| PENDING → APPROVED | `approve` | T2 | `requires_distinct_actor`, `requires_distinct_human` | Approver ≠ originator + must be human |
| PENDING → REJECTED | `reject` | T1 | — | Note recommended |
| PENDING → WITHDRAWN | `withdraw` | T1 | `only_originator` | Originator can withdraw their own request |
| PENDING → EXPIRED | `expire` | T0 | `system_only` | Sweeper after timeout (5 business days default) |

---

## `workflow_run` FSM

Tracks one execution of a workflow against a period.

**States:** INITIATED, RUNNING, SUCCESS, FAILED, CANCELLED, TIMED_OUT
**Terminal:** SUCCESS, FAILED, CANCELLED, TIMED_OUT
**Default timeout:** 60 minutes

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| INITIATED → RUNNING | `start` | T0 | `system_only` | Acquire advisory lock + begin |
| RUNNING → SUCCESS | `complete` | T0 | `system_only` | Workflow completed cleanly |
| RUNNING → FAILED | `fail` | T0 | `system_only` | Recovery sweeper transitions orphans here at startup |
| RUNNING → CANCELLED | `cancel` | T1 | — | Operator cancellation |
| RUNNING → TIMED_OUT | `timeout` | T0 | `system_only` | Per-run timeout expired (60 min default) |

---

## `agent_session` FSM

Tracks one LLM agent conversation.

**States:** STARTED, IN_TURN, AWAITING_APPROVAL, COMPLETED, TIMED_OUT, ABORTED
**Terminal:** COMPLETED, TIMED_OUT, ABORTED
**Default timeout:** 30 minutes between human inputs

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| STARTED → IN_TURN | `begin_turn` | T0 | `system_only` | Agent begins generating |
| IN_TURN → AWAITING_APPROVAL | `surface_approval` | T0 | `system_only` | T2/T3 envelope surfaced; pause |
| AWAITING_APPROVAL → IN_TURN | `resume` | T0 | `system_only` | Human resolved envelope; agent continues |
| IN_TURN → COMPLETED | `complete` | T0 | `system_only` | Agent finished cleanly |
| IN_TURN → TIMED_OUT | `timeout` | T0 | `system_only` | Per-session timeout (30 min default) |
| IN_TURN → ABORTED | `abort` | T1 | — | Operator aborts; partial state rolls back |

---

## `ingestion_job` FSM

Tracks one adapter fetch + import job.

**States:** SCHEDULED, FETCHING, VALIDATING, IMPORTING, COMPLETED, PARTIAL, FAILED
**Terminal:** COMPLETED, PARTIAL, FAILED
**Default timeout:** 15 minutes

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| SCHEDULED → FETCHING | `start` | T0 | `system_only` | Worker begins adapter fetch |
| FETCHING → VALIDATING | `validate` | T0 | `system_only` | Fetch done; validate against schema fingerprint |
| VALIDATING → IMPORTING | `import_` | T0 | `system_only` | Validation passed |
| IMPORTING → COMPLETED | `complete` | T0 | `system_only` | All rows imported cleanly |
| IMPORTING → PARTIAL | `partial_complete` | T0 | `system_only` | Some rows failed (recorded as exceptions) |
| FETCHING → FAILED | `fail_fetch` | T0 | `system_only` | Network/auth/upstream failure |
| VALIDATING → FAILED | `fail_validate` | T0 | `system_only` | Schema drift or malformed records |
| IMPORTING → FAILED | `fail_import` | T0 | `system_only` | DB constraint or transaction error |

---

## `exception` FSM

Tracks one detected anomaly through triage.

**States:** DETECTED, ASSIGNED, INVESTIGATING, ESCALATED, RESOLVED, DISMISSED
**Terminal:** RESOLVED, DISMISSED
**Default aged-exception threshold:** 5 business days

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| DETECTED → ASSIGNED | `assign` | T1 | — | Operator (or auto-router) assigns owner |
| ASSIGNED → INVESTIGATING | `investigate` | T0 | — | Owner opens the exception |
| INVESTIGATING → RESOLVED | `resolve` | T2 | `requires_distinct_actor` | Resolver ≠ detector |
| INVESTIGATING → DISMISSED | `dismiss` | T1 | — | False positive (note required) |
| INVESTIGATING → ESCALATED | `escalate` | T1 | — | Escalate to manager-tier human |
| ESCALATED → RESOLVED | `manager_resolve` | T2 | `requires_distinct_human` | Manager resolves; must be different human |
| ESCALATED → DISMISSED | `manager_dismiss` | T1 | — | Manager dismisses with note |

---

## `period_close` FSM

Tracks one legal entity's monthly close.

**States:** OPEN, CLOSING, CLOSED
**Terminal:** *(none — closed periods can be reopened under T3 dual-approval)*

### Transitions

| From → To | Name | Tier | Identity flags | Notes |
|---|---|---|---|---|
| OPEN → CLOSING | `begin_close` | T1 | — | Controller initiates close |
| CLOSING → CLOSED | `finalize` | T2 | `requires_distinct_actor` | Final sign-off; signer ≠ initiator |
| CLOSED → OPEN | `reopen` | T3 | `requires_distinct_human` | Reopen for late adjustments; two distinct humans on the audit row |

---

## Construction-time invariants

Every FSM enforces at construction:

- **No transitions from terminal states.** A terminal state by definition has
  no outgoing transitions. Adding one fails at FSM construction with
  `InvariantViolation`.
- **All transitions have a Tier.** No transition may be tier-less; the gate
  needs the tier to route.
- **No duplicate `(from_state, name)` transitions.** Each transition is
  uniquely identifiable.
- **All `from_state` and `to_state` values are in the declared `states` set.**
  Catches typos at startup, not at first transition attempt.

## Runtime invariants

Every transition runs four checks (in order, fail-fast):

1. The transition exists for `(from_state, name)` — else `TransitionError`
2. `system_only` — if true, caller must be a system actor — else `TransitionError`
3. `only_originator` — if true, `actor_id` must equal `originator_id` — else `TransitionError`
4. `requires_distinct_actor` — `actor_id` must differ from `previous_actor_id` (when provided)
5. `requires_distinct_human` — `actor_kind` must be `"human"` AND `actor_id` must differ from `previous_actor_id`

The 1+4+5 combination is what gives FSM-level SoD enforcement on top of
the gate's match-confirm SoD.

## Where to go next

- [State machines (concept)](../concepts/state-machines.md) — the mental model
- [The policy gate](../concepts/the-policy-gate.md) — tier routing for transitions
- [MCP tools reference](mcp-tools.md) — which tools exercise which FSMs
- [Extending closegate](../for-engineers/extending-closegate.md) — how to declare your own FSM
