"""Ingestion job lifecycle FSM.

One row per scheduled adapter fetch. The job moves through fetching →
validating → importing; can land COMPLETED, FAILED, or PARTIAL (per-row
best-effort with some failures recorded).

```
SCHEDULED ──start (T0, system)──► FETCHING ──validate (T0, system)──► VALIDATING
                                     │                                    │
                                     │                                    ├─import (T0, system)──► IMPORTING
                                     │                                    │                          │
                                     │                                    │                          ├─complete (T0, system)──► COMPLETED [terminal]
                                     │                                    │                          ├─partial_complete (T0, system)──► PARTIAL [terminal]
                                     │                                    │                          └─fail (T0, system)──► FAILED [terminal]
                                     │                                    └─fail (T0, system)──► FAILED [terminal]
                                     └─fail (T0, system)──► FAILED [terminal]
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

SCHEDULED = "SCHEDULED"
FETCHING = "FETCHING"
VALIDATING = "VALIDATING"
IMPORTING = "IMPORTING"
COMPLETED = "COMPLETED"
PARTIAL = "PARTIAL"
FAILED = "FAILED"

# Default per-job wall-clock cap: 15 minutes. Long bulk imports should override.
DEFAULT_TIMEOUT_SECONDS = 15 * 60

INGESTION_JOB_FSM = StateMachine(
    name="ingestion_job",
    states=frozenset({SCHEDULED, FETCHING, VALIDATING, IMPORTING, COMPLETED, PARTIAL, FAILED}),
    terminal=frozenset({COMPLETED, PARTIAL, FAILED}),
    transitions=[
        Transition(
            from_state=SCHEDULED,
            to_state=FETCHING,
            name="start",
            tier=Tier.T0,
            system_only=True,
            description="Worker picks up the job and begins fetching from the adapter.",
        ),
        Transition(
            from_state=FETCHING,
            to_state=VALIDATING,
            name="validate",
            tier=Tier.T0,
            system_only=True,
            description="Fetch complete; validate against schema fingerprint + invariants.",
        ),
        Transition(
            from_state=VALIDATING,
            to_state=IMPORTING,
            name="import_",
            tier=Tier.T0,
            system_only=True,
            description="Validation passed; persist to closegate stores.",
        ),
        Transition(
            from_state=IMPORTING,
            to_state=COMPLETED,
            name="complete",
            tier=Tier.T0,
            system_only=True,
            description="Import finished cleanly with no failed rows.",
        ),
        Transition(
            from_state=IMPORTING,
            to_state=PARTIAL,
            name="partial_complete",
            tier=Tier.T0,
            system_only=True,
            description="Import finished with some failed rows recorded as exceptions.",
        ),
        Transition(
            from_state=FETCHING,
            to_state=FAILED,
            name="fail_fetch",
            tier=Tier.T0,
            system_only=True,
            description="Fetch failed (network, auth, upstream outage).",
        ),
        Transition(
            from_state=VALIDATING,
            to_state=FAILED,
            name="fail_validate",
            tier=Tier.T0,
            system_only=True,
            description="Validation failed (schema drift, malformed records).",
        ),
        Transition(
            from_state=IMPORTING,
            to_state=FAILED,
            name="fail_import",
            tier=Tier.T0,
            system_only=True,
            description="Import aborted (DB constraint, transaction error).",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
