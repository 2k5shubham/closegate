"""Period close lifecycle FSM.

A period (e.g. "2026-04 for entity us-parent") moves from OPEN → CLOSING →
CLOSED. Reopening a closed period is a T3 dual-approval event — controllers
need explicit override authority + an audit trail.

```
OPEN ──begin_close (T1)──► CLOSING ──finalize (T2, distinct actor)──► CLOSED [terminal effectively]
                                                                          │
                                                                          └─reopen (T3, dual human)──► OPEN
```

Note: CLOSED is *not* in `terminal` because reopening is a real workflow.
The dual-human requirement on reopen + the audit trail of the original close +
reopen events is what makes it safe.
"""

from __future__ import annotations

from closegate_policy.fsm.base import (
    ALL_TRANSITIONS_HAVE_TIER,
    NO_TRANSITIONS_FROM_TERMINAL,
    StateMachine,
    Transition,
)
from closegate_policy.tiers import Tier

OPEN = "OPEN"
CLOSING = "CLOSING"
CLOSED = "CLOSED"

PERIOD_CLOSE_FSM = StateMachine(
    name="period_close",
    states=frozenset({OPEN, CLOSING, CLOSED}),
    terminal=frozenset(),  # CLOSED is reopenable — no terminal states
    transitions=[
        Transition(
            from_state=OPEN,
            to_state=CLOSING,
            name="begin_close",
            tier=Tier.T1,
            description="Controller initiates close: workflow runs start firing.",
        ),
        Transition(
            from_state=CLOSING,
            to_state=CLOSED,
            name="finalize",
            tier=Tier.T2,
            requires_distinct_actor=True,
            description=(
                "Final controller sign-off after all matches confirmed and "
                "exceptions resolved. SoD: signer must differ from the close-initiator."
            ),
        ),
        Transition(
            from_state=CLOSED,
            to_state=OPEN,
            name="reopen",
            tier=Tier.T3,
            requires_distinct_human=True,
            description=(
                "Reopen a closed period for late adjustments. T3 dual-approval: "
                "two distinct humans, both must confirm. Audit log captures both."
            ),
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
