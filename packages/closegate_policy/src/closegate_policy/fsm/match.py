"""Match lifecycle FSM.

Lifted (and formalized) from the existing engine/state_machine.py. The state
graph mirrors the original implementation; the new layer is the per-transition
Tier tagging so the gate can route each transition uniformly.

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
"""

from __future__ import annotations

from closegate_policy.fsm.base import (
    ALL_TRANSITIONS_HAVE_TIER,
    NO_TRANSITIONS_FROM_TERMINAL,
    StateMachine,
    Transition,
)
from closegate_policy.tiers import Tier

UNMATCHED = "UNMATCHED"
PROPOSED = "PROPOSED_MATCH"
CONFIRMED = "CONFIRMED"
REJECTED = "REJECTED"
EXCEPTION = "EXCEPTION"


MATCH_FSM = StateMachine(
    name="match",
    states=frozenset({UNMATCHED, PROPOSED, CONFIRMED, REJECTED, EXCEPTION}),
    terminal=frozenset({CONFIRMED, REJECTED}),
    transitions=[
        Transition(
            from_state=UNMATCHED,
            to_state=PROPOSED,
            name="propose",
            tier=Tier.T0,
            description="Engine or LLM proposes a match.",
        ),
        Transition(
            from_state=PROPOSED,
            to_state=CONFIRMED,
            name="confirm",
            tier=Tier.T2,
            requires_distinct_actor=True,
            description=(
                "Confirm a proposed match. SoD: confirmer must differ from "
                "proposer. Above materiality requires human actor (gate enforces "
                "via tier route)."
            ),
        ),
        Transition(
            from_state=PROPOSED,
            to_state=REJECTED,
            name="reject",
            tier=Tier.T1,
            description=(
                "Reject a proposed match. Frees the entries back to UNMATCHED "
                "in the engine layer (separate from this FSM)."
            ),
        ),
        Transition(
            from_state=PROPOSED,
            to_state=EXCEPTION,
            name="flag_exception",
            tier=Tier.T1,
            description="Escalate a proposed match to exception status.",
        ),
        Transition(
            from_state=EXCEPTION,
            to_state=PROPOSED,
            name="investigate_repropose",
            tier=Tier.T0,
            description="After investigation, re-propose with new evidence.",
        ),
        Transition(
            from_state=EXCEPTION,
            to_state=CONFIRMED,
            name="resolve_dual",
            tier=Tier.T3,
            requires_distinct_human=True,
            description=(
                "Force-confirm an exception under dual-human approval. "
                "Reserved for explainable controllers' overrides; audit trail "
                "captures both actors."
            ),
        ),
        Transition(
            from_state=EXCEPTION,
            to_state=REJECTED,
            name="dismiss_with_note",
            tier=Tier.T1,
            description="Dismiss an exception as a false positive (note required).",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
