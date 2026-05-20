"""Workflow run lifecycle FSM.

A workflow run represents one invocation of a closegate workflow against a
period (e.g. "April 2026 reconciliation for the us-parent entity"). The run is
serialized via the closegate_policy.locks advisory lock — only one run per
(workflow, period, entity) can be RUNNING at a time. Crash recovery at startup
moves orphan RUNNING runs to FAILED with an audit note.

```
INITIATED ──start (T0, system)──► RUNNING ──complete (T0, system)──► SUCCESS  [terminal]
                                     ├──fail (T0, system)────────────► FAILED   [terminal]
                                     ├──cancel (T1)──────────────────► CANCELLED[terminal]
                                     └──timeout (T0, system)──────────► TIMED_OUT[terminal]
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

INITIATED = "INITIATED"
RUNNING = "RUNNING"
SUCCESS = "SUCCESS"
FAILED = "FAILED"
CANCELLED = "CANCELLED"
TIMED_OUT = "TIMED_OUT"

# Default per-run timeout: 60 minutes. Workflows that legitimately take longer
# should override this in their policy.yaml fsm_timeouts section.
DEFAULT_TIMEOUT_SECONDS = 60 * 60

WORKFLOW_RUN_FSM = StateMachine(
    name="workflow_run",
    states=frozenset({INITIATED, RUNNING, SUCCESS, FAILED, CANCELLED, TIMED_OUT}),
    terminal=frozenset({SUCCESS, FAILED, CANCELLED, TIMED_OUT}),
    transitions=[
        Transition(
            from_state=INITIATED,
            to_state=RUNNING,
            name="start",
            tier=Tier.T0,
            system_only=True,
            description="Acquire advisory lock and begin executing the workflow.",
        ),
        Transition(
            from_state=RUNNING,
            to_state=SUCCESS,
            name="complete",
            tier=Tier.T0,
            system_only=True,
            description="Workflow completed without unhandled errors.",
        ),
        Transition(
            from_state=RUNNING,
            to_state=FAILED,
            name="fail",
            tier=Tier.T0,
            system_only=True,
            description=(
                "Workflow raised an unhandled exception. Recovery sweeper "
                "transitions orphaned RUNNING runs here at startup."
            ),
        ),
        Transition(
            from_state=RUNNING,
            to_state=CANCELLED,
            name="cancel",
            tier=Tier.T1,
            description="Operator cancellation. Audit captures who and why.",
        ),
        Transition(
            from_state=RUNNING,
            to_state=TIMED_OUT,
            name="timeout",
            tier=Tier.T0,
            system_only=True,
            timeout_seconds=DEFAULT_TIMEOUT_SECONDS,
            description="Per-run timeout expired before the workflow completed.",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
