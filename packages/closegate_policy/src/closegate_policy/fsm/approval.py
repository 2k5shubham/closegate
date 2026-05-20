"""Approval envelope lifecycle FSM.

When the gate routes a tool call to T2 or T3, an approval envelope is created.
Humans see the envelope in the inbox and approve, reject, or let it expire.
The originator can withdraw their own request before approval.

```
CREATED ──submit (T0)──► PENDING ──approve (T2, distinct human)──► APPROVED [terminal]
                            ├──reject (T1)─────────────────────────► REJECTED  [terminal]
                            ├──withdraw (T1, only_originator)──────► WITHDRAWN [terminal]
                            └──expire (T0, system_only)─────────────► EXPIRED   [terminal]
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

CREATED = "CREATED"
PENDING = "PENDING"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
WITHDRAWN = "WITHDRAWN"
EXPIRED = "EXPIRED"

# Default expiry: 5 business days (mirrors the spec's aged-exception threshold).
# Sweepers convert expired pending approvals to EXPIRED.
DEFAULT_EXPIRY_DAYS = 5

APPROVAL_FSM = StateMachine(
    name="approval",
    states=frozenset({CREATED, PENDING, APPROVED, REJECTED, WITHDRAWN, EXPIRED}),
    terminal=frozenset({APPROVED, REJECTED, WITHDRAWN, EXPIRED}),
    transitions=[
        Transition(
            from_state=CREATED,
            to_state=PENDING,
            name="submit",
            tier=Tier.T0,
            description="Engine creates the envelope and surfaces it in the inbox.",
        ),
        Transition(
            from_state=PENDING,
            to_state=APPROVED,
            name="approve",
            tier=Tier.T2,
            requires_distinct_actor=True,
            requires_distinct_human=True,
            description=(
                "Approve a pending request. Approver must be a different human "
                "from the actor that triggered the gate (SoD)."
            ),
        ),
        Transition(
            from_state=PENDING,
            to_state=REJECTED,
            name="reject",
            tier=Tier.T1,
            description="Reject a pending request (note recommended).",
        ),
        Transition(
            from_state=PENDING,
            to_state=WITHDRAWN,
            name="withdraw",
            tier=Tier.T1,
            only_originator=True,
            description="The originator withdraws their own request.",
        ),
        Transition(
            from_state=PENDING,
            to_state=EXPIRED,
            name="expire",
            tier=Tier.T0,
            system_only=True,
            timeout_seconds=DEFAULT_EXPIRY_DAYS * 24 * 3600,
            description="Background sweeper expires the request after timeout.",
        ),
    ],
    invariants=[NO_TRANSITIONS_FROM_TERMINAL, ALL_TRANSITIONS_HAVE_TIER],
)
