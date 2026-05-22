---
title: State machines — the seven lifecycles in closegate
description: How closegate models every lifecycle (match, approval, workflow run, agent session, ingestion, exception, period close) as a declarative finite state machine an auditor can read in 30 seconds.
---

# State machines

<div class="answer-box" markdown>
**closegate models every lifecycle as a declarative finite state machine** — there are seven of them, all shipped today: Match, Approval envelope, Workflow run, Agent session, Ingestion job, Exception, and Period close. The same declaration drives the runtime, so there is no hidden state code elsewhere. This is how closegate answers "what happens when two people click Approve at the same time?" or "what if Slack is down mid-decision?" — every transition is explicit, audited, and diagrammable.
</div>

> "What happens when two people click Approve at the same time?"
> "What happens if Slack is down when the agent is mid-decision?"
> "What happens if the close-day controller's laptop crashes?"

closegate answers these by making every lifecycle a **declarative finite
state machine**. There are seven of them, all shipped today. This page is
a plain-English tour of what they do and why they exist.

## Why state machines

Most finance software grows organically: "we just need a status field,"
which becomes seven status fields, which becomes "wait, can a match really
go from PROPOSED straight to REJECTED, or does it have to go through
something first?", which becomes "what if two people are looking at the
same match and click different buttons?". A year in, nobody can answer
those questions without reading the code.

closegate declares every lifecycle up front, with a state-graph diagram
that an auditor can read in 30 seconds. The same declaration drives the
runtime — there is no hidden state-machine code elsewhere.

## The seven lifecycles

| Lifecycle | What it tracks | Terminal states |
|---|---|---|
| **Match** | One reconciliation match (proposed, confirmed, rejected, exception) | CONFIRMED, REJECTED |
| **Approval envelope** | One pending HITL request | APPROVED, REJECTED, WITHDRAWN, EXPIRED |
| **Workflow run** | One execution of a workflow against a period | SUCCESS, FAILED, CANCELLED, TIMED_OUT |
| **Agent session** | One LLM conversation | COMPLETED, TIMED_OUT, ABORTED |
| **Ingestion job** | One adapter fetch + import | COMPLETED, PARTIAL, FAILED |
| **Exception** | One detected anomaly being triaged | RESOLVED, DISMISSED |
| **Period close** | One legal entity's monthly close | *(none — closed periods can be reopened under T3 dual-approval)* |

## Example: the Match FSM

```
              ┌─ confirm (T2, distinct actor) ──► CONFIRMED  [terminal]
              │
UNMATCHED ──propose (T0)──► PROPOSED ──reject (T1) ──────► REJECTED   [terminal]
                                │
                                ├─flag_exception (T1)──► EXCEPTION
                                                          │
                                                          ├─investigate_repropose (T0)──► PROPOSED
                                                          ├─resolve_dual (T3)──► CONFIRMED [terminal]
                                                          └─dismiss_with_note (T1)──► REJECTED [terminal]
```

Every arrow carries a tier (T0/T1/T2/T3) so the policy gate routes
uniformly regardless of which transition fires.

## What FSMs protect against

### Concurrent transitions

If two people click Approve on the same envelope simultaneously, only one
of them succeeds. The losing transition fails with a clear
`TransitionError` — and the audit log records both attempts.

### Crash recovery

A workflow run in `RUNNING` state when the host crashes is detected by
the startup sweeper (M0.4 — landing next) and transitioned to `FAILED`
with an audit note. No record is left orphaned in a non-terminal state.

### Aged-out approvals

An approval envelope sitting in `PENDING` for more than 5 business days
is system-transitioned to `EXPIRED`. The expiry is a T0 transition
performed by a `closegate:sweeper` system actor; humans never need to
remember to clean up.

### Period reopen safety

Reopening a closed period is a T3 transition. The FSM enforces:

- `requires_distinct_human=True` — two different humans must approve
- Both actor IDs are recorded in the audit row
- A reopen is itself a state change, so it's gated, audited, and replayable

## What FSMs do *not* do

They do not enforce anything related to the *content* of a transition —
that's the policy gate's job. They enforce **structure**: which states
exist, which transitions are legal, which transitions require which
identity properties. The gate decides whether *this* confirm by *this*
actor on *this* amount is allowed; the FSM just guarantees that "confirm
from EXCEPTION" is a transition that exists at all.

## How developers add a new FSM

```python
from closegate_policy.fsm.base import StateMachine, Transition
from closegate_policy.tiers import Tier

MY_FSM = StateMachine(
    name="my_workflow",
    states=frozenset({"NEW", "PROCESSING", "DONE", "FAILED"}),
    terminal=frozenset({"DONE", "FAILED"}),
    transitions=[
        Transition("NEW", "PROCESSING", "start", tier=Tier.T0),
        Transition("PROCESSING", "DONE", "complete", tier=Tier.T1),
        Transition("PROCESSING", "FAILED", "fail", tier=Tier.T0, system_only=True),
    ],
)
```

Construction-time validation enforces: terminal states have no outgoing
transitions, every transition has a Tier, no two transitions share
`(from_state, name)`. Property-based tests catch invariant violations
across the entire transition table.

## Where to go next

- [What we automate](what-we-automate.md) — the tier model that drives FSM routing
- [The policy gate](the-policy-gate.md) — the gate that enforces tier rules at every transition
