"""closegate_policy — the chokepoint for finance AI agents.

Shipped foundations:

- ``closegate_policy.money``     — Decimal-only Money + Currency types, boundary rounding
- ``closegate_policy.calendar``  — per-entity business-day calendars + arithmetic
- ``closegate_policy.clock``     — single source of UTC time, fake_now() for tests
- ``closegate_policy.tiers``     — T0/T1/T2/T3 automation routing + register_tool decorator
- ``closegate_policy.fsm``       — declarative state machines (match, approval, workflow_run, ...)
- ``closegate_policy.clauses``   — PolicyReason + PolicyClause + verbatim text builders
- ``closegate_policy.audit``     — append-only audit subscriber registry
- ``closegate_policy.identity``  — Actor + ActorKind + SoD primitives
- ``closegate_policy.gate``      — pure-function gate (Action / Decision / evaluate)
- ``closegate_policy.txn``       — atomic transaction context (gate + state + audit + outbox)
- ``closegate_policy.locks``     — advisory single-writer locks per (workflow, period, entity)

Planned (M2):

- ``closegate_policy.recovery``    — startup sweeper for orphaned workflow runs
- ``closegate_policy.audit_chain`` — hash-chained tamper-evidence beyond the
  in-process SQLite trigger guard
"""

from closegate_policy import (
    audit,
    calendar,
    clauses,
    clock,
    fsm,
    gate,
    identity,
    locks,
    money,
    tiers,
    txn,
)
from closegate_policy.audit import AuditEvent, emit, subscribe, unsubscribe
from closegate_policy.clauses import (
    PolicyClause,
    PolicyReason,
    build_policy_clauses,
    strategy_clause,
)
from closegate_policy.gate import (
    Action,
    ActorContext,
    Allow,
    Decision,
    Deny,
    MatchContext,
    PolicyConfig,
    RequireHumanApproval,
    evaluate,
)
from closegate_policy.identity import (
    Actor,
    ActorKind,
    actor_from_id,
    derive_actor_kind,
    violates_dual_human,
    violates_sod,
)
from closegate_policy.locks import LockHeld, advisory
from closegate_policy.tiers import Tier, get_tool_info, register_tool
from closegate_policy.txn import (
    IdempotencyHit,
    OutboxEntry,
    Transaction,
    atomic,
    lookup_idempotency,
    record_idempotency,
)

__all__ = [
    # Submodules
    "audit",
    "calendar",
    "clauses",
    "clock",
    "fsm",
    "gate",
    "identity",
    "locks",
    "money",
    "tiers",
    "txn",
    # Tier model
    "Tier",
    "register_tool",
    "get_tool_info",
    # Clauses
    "PolicyReason",
    "PolicyClause",
    "build_policy_clauses",
    "strategy_clause",
    # Audit
    "AuditEvent",
    "emit",
    "subscribe",
    "unsubscribe",
    # Gate (pure function)
    "Action",
    "ActorContext",
    "Allow",
    "Decision",
    "Deny",
    "MatchContext",
    "PolicyConfig",
    "RequireHumanApproval",
    "evaluate",
    # Identity
    "Actor",
    "ActorKind",
    "actor_from_id",
    "derive_actor_kind",
    "violates_sod",
    "violates_dual_human",
    # Locks
    "LockHeld",
    "advisory",
    # Transaction + idempotency
    "Transaction",
    "OutboxEntry",
    "atomic",
    "IdempotencyHit",
    "lookup_idempotency",
    "record_idempotency",
]
__version__ = "0.1.0"
