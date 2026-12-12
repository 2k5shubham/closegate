"""Exception (anomaly) lifecycle FSM.

When the engine cannot match an entry, or when a matcher detects an anomaly,
an exception record is created. Humans triage it: assign → investigate →
resolve / dismiss / escalate.

```
DETECTED ──assign (T1)──► ASSIGNED ──investigate (T0)──► INVESTIGATING
                                                              │
                                                              ├─resolve (T2, distinct actor)──► RESOLVED [terminal]
                                                              ├─dismiss (T1)─────────────────► DISMISSED [terminal]
                                                              └─escalate (T1)───────────────► ESCALATED
                                                                                                  │
                                                                                                  ├─resolve (T2, distinct human)──► RESOLVED [terminal]
                                                                                                  └─dismiss (T1)──────────────────► DISMISSED [terminal]
```
"""

from __future__ import annotations

from closegate_policy.fsm.base import (
    ALL_TRANSITIONS_HAVE_TIER,
    NO_TRANSITIONS_FROM_TERMINAL,
    StateMachine,
    Transition,
)
from closegate_policy.tiers import Tier

DETECTED = "DETECTED"
ASSIGNED = "ASSIGNED"
INVESTIGATING = "INVESTIGATING"
ESCALATED = "ESCALATED"
RESOLVED = "RESOLVED"
DISMISSED = "DISMISSED"

# Default aged-exception threshold: 5 business days (mirrors the spec). Sweepers
# escalate exceptions sitting in DETECTED/ASSIGNED beyond this.
DEFAULT_AGE_DAYS = 5

EXCEPTION_FSM = StateMachine(
    name="exception",
    states=frozenset({DETECTED, ASSIGNED, INVESTIGATING, ESCALATED, RESOLVED, DISMISSED}),
    terminal=frozenset({RESOLVED, DISMISSED}),
    transitions=[
        Transition(
            from_state=DETECTED,
            to_state=ASSIGNED,
            name="assign",
            tier=Tier.T1,
            description="Operator (or auto-router) assigns the exception to an owner.",
        ),
        Transition(
            from_state=ASSIGNED,
            to_state=INVESTIGATING,
            name="investigate",
            tier=Tier.T0,
            description="Owner opens the exception and starts investigating.",
        ),
        Transition(
            from_state=INVESTIGATING,
            to_state=RESOLVED,
            name="resolve",
            tier=Tier.T2,
            requires_distinct_actor=True,
            description=(
                "Investigator resolves with a fix. SoD: resolver must differ from "
                "the actor who created the exception."
            ),
        ),
        Transition(
            from_state=INVESTIGATING,
            to_state=DISMISSED,
            name="dismiss",
            tier=Tier.T1,
            description="Investigator marks the exception as a false positive (note required).",
        ),
        Transition(
            from_state=INVESTIGATING,
            to_state=ESCALATED,
            name="escalate",
            tier=Tier.T1,
            description="Investigator escalates to a manager / approver.",
        ),
        Transition(
            from_state=ESCALATED,
            to_state=RESOLVED,
            name="manager_resolve",
            tier=Tier.T2,
            requires_distinct_human=True,
            description="Escalator resolves the exception (different human from investigator).",
        ),
        Transition(
            from_state=ESCALATED,
            to_state=DISMISSED,
            name="manager_dismiss",
            tier=Tier.T1,
            description="Escalator dismisses with a note.",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
