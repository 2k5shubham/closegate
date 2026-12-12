"""Verbatim policy-clause map — engine adapter over closegate_policy.clauses.

The source of truth for ``PolicyReason``, ``PolicyClause``, ``build_policy_clauses``,
and ``strategy_clause`` is :mod:`closegate_policy.clauses`. This module re-exports
that surface so all existing engine + test imports keep working.

The engine-specific adapter is :func:`strategy_clause` below, which accepts the
engine's :class:`closegate_engine.domain.models.MatchType` enum and delegates to
the policy-package implementation that takes the underlying string.
"""

from __future__ import annotations

from closegate_policy.clauses import (
    PolicyClause,
    PolicyReason,
    build_policy_clauses,
)
from closegate_policy.clauses import strategy_clause as _strategy_clause_str

from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import MatchType

__all__ = [
    "PolicyClause",
    "PolicyReason",
    "build_policy_clauses",
    "strategy_clause",
]


def strategy_clause(spec: MatchingSpec, match_type: MatchType) -> PolicyClause:
    """Engine-side wrapper: takes the typed MatchType enum, delegates with `.value`.

    The pure-string form lives in :func:`closegate_policy.clauses.strategy_clause`
    so it's reusable from other workflow packages (AP, AR cash app, etc.) without
    importing the engine's MatchType enum.
    """
    return _strategy_clause_str(spec, match_type.value)
