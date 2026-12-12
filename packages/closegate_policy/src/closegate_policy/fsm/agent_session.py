"""Agent session lifecycle FSM.

One row per LLM agent conversation. The session sits in IN_TURN while the
model is generating; transitions to AWAITING_APPROVAL when a T2/T3 tool call
surfaces an envelope; returns to IN_TURN after the human resolves the envelope;
and terminates as COMPLETED, TIMED_OUT, or ABORTED.

```
STARTED ──begin_turn (T0, system)──► IN_TURN
                                        ├─surface_approval (T0, system)──► AWAITING_APPROVAL
                                        │                                       │
                                        │                                       └─resume (T0, system)──► IN_TURN
                                        ├─complete (T0, system)──► COMPLETED   [terminal]
                                        ├─timeout (T0, system)──► TIMED_OUT    [terminal]
                                        └─abort (T1)──────────────► ABORTED    [terminal]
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

STARTED = "STARTED"
IN_TURN = "IN_TURN"
AWAITING_APPROVAL = "AWAITING_APPROVAL"
COMPLETED = "COMPLETED"
TIMED_OUT = "TIMED_OUT"
ABORTED = "ABORTED"

# Default per-session wall-clock cap: 30 minutes between human inputs.
# Sweepers transition expired sessions to TIMED_OUT.
DEFAULT_TIMEOUT_SECONDS = 30 * 60

AGENT_SESSION_FSM = StateMachine(
    name="agent_session",
    states=frozenset({STARTED, IN_TURN, AWAITING_APPROVAL, COMPLETED, TIMED_OUT, ABORTED}),
    terminal=frozenset({COMPLETED, TIMED_OUT, ABORTED}),
    transitions=[
        Transition(
            from_state=STARTED,
            to_state=IN_TURN,
            name="begin_turn",
            tier=Tier.T0,
            system_only=True,
            description="Agent begins generating tokens for the first turn.",
        ),
        Transition(
            from_state=IN_TURN,
            to_state=AWAITING_APPROVAL,
            name="surface_approval",
            tier=Tier.T0,
            system_only=True,
            description="Agent's tool call surfaced a T2/T3 envelope; pause until resolved.",
        ),
        Transition(
            from_state=AWAITING_APPROVAL,
            to_state=IN_TURN,
            name="resume",
            tier=Tier.T0,
            system_only=True,
            description="Human resolved the envelope; agent resumes generating.",
        ),
        Transition(
            from_state=IN_TURN,
            to_state=COMPLETED,
            name="complete",
            tier=Tier.T0,
            system_only=True,
            description="Agent finished without unhandled errors.",
        ),
        Transition(
            from_state=IN_TURN,
            to_state=TIMED_OUT,
            name="timeout",
            tier=Tier.T0,
            system_only=True,
            timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            description="Per-session timeout expired (no human input or completion).",
        ),
        Transition(
            from_state=IN_TURN,
            to_state=ABORTED,
            name="abort",
            tier=Tier.T1,
            description="Operator aborts the session; partial state rolls back via gate transactions.",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
