"""Declarative state machines for closegate lifecycles.

Every lifecycle in closegate is a declarative FSM defined here. Transitions
register with the policy gate so each state change is gated, audited, and
SoD-enforced uniformly.

FSMs shipped:
  - match           — Match lifecycle (UNMATCHED → PROPOSED → CONFIRMED / REJECTED / EXCEPTION)
  - approval        — Approval envelope lifecycle
  - workflow_run    — Workflow run lifecycle
  - agent_session   — Agent session lifecycle (M0.4 expansion)
  - ingestion_job   — Ingestion job lifecycle (M0.4 expansion)
  - exception       — Exception lifecycle (M0.4 expansion)
  - period_close    — Period close lifecycle (M0.4 expansion)

Each FSM lives in its own module (e.g. `closegate_policy.fsm.match`) and is
constructed via the `StateMachine`, `Transition`, and `Invariant` primitives
from `closegate_policy.fsm.base`.
"""

from closegate_policy.fsm.base import (
    Invariant,
    InvariantViolation,
    StateMachine,
    Transition,
    TransitionError,
)

__all__ = [
    "Invariant",
    "InvariantViolation",
    "StateMachine",
    "Transition",
    "TransitionError",
]
