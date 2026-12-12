"""The single policy chokepoint — engine adapter over closegate_policy.gate.

The decision matrix and verbatim rule emission live in
:func:`closegate_policy.gate.evaluate`. This module is the engine-side
adapter that:

1. Adapts ``MatchingSpec`` into a :class:`closegate_policy.gate.PolicyConfig`
   at construction time
2. Adapts the engine's Pydantic ``Match`` + ``Actor`` into the duck-typed
   :class:`MatchContext` + :class:`ActorContext` at gate-call time
3. Delegates to :func:`closegate_policy.gate.evaluate`

The public API of this module — ``Policy``, ``Action``, ``Allow``,
``Deny``, ``RequireHumanApproval``, ``Decision`` — is unchanged. Existing
service code, MCP tools, and tests continue to use it without changes.

Workflow packages (M3 AP 3-way match, M4 AR cash app) bypass this
adapter and call :func:`closegate_policy.gate.evaluate` directly.
"""

from __future__ import annotations

from closegate_policy.clauses import build_policy_clauses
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

from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import Actor, Match
from closegate_engine.engine.policy_clauses import strategy_clause

__all__ = [
    "Action",
    "Allow",
    "Decision",
    "Deny",
    "Policy",
    "RequireHumanApproval",
]


class Policy:
    """Engine-side gate adapter. Constructed once at startup; stateless after."""

    def __init__(self, spec: MatchingSpec):
        self.spec = spec
        self.cap = spec.materiality_threshold_usd
        self.always_human_accounts = set(spec.always_human_accounts)
        self.no_auto_confirm_types: set[str] = {
            s.name for s in spec.strategies if not s.auto_confirm
        }
        self.clauses = build_policy_clauses(spec)
        # Build per-strategy clauses up-front so the pure function gets a
        # ready map rather than a closure over the engine's MatchType enum.
        from closegate_engine.domain.models import MatchType

        self._strategy_clauses_by_match_type = {
            mt.value: strategy_clause(spec, mt)
            for mt in MatchType
            if mt.value in self.no_auto_confirm_types
        }
        self._config = PolicyConfig(
            materiality_threshold_usd=spec.materiality_threshold_usd,
            always_human_accounts=frozenset(self.always_human_accounts),
            no_auto_confirm_match_types=frozenset(self.no_auto_confirm_types),
            clauses=self.clauses,
            strategy_clauses_by_match_type=self._strategy_clauses_by_match_type,
        )

    def gate(
        self,
        action: Action,
        match: Match,
        actor: Actor,
        match_account_codes: set[str],
        rationale: str | None = None,
    ) -> Decision:
        """Adapt + delegate to closegate_policy.gate.evaluate.

        The adaptation is mechanical: every Pydantic field is read into the
        corresponding boundary-context field. The pure function does the
        actual decision work.
        """
        return evaluate(
            action=action,
            match=MatchContext(
                match_id=match.id,
                state=match.state.value,
                proposed_by=match.proposed_by,
                source=match.source.value,
                match_type=match.match_type.value,
                amount_usd=match.amount_usd,
            ),
            actor=ActorContext(
                id=actor.id,
                kind=actor.kind.value,
            ),
            match_account_codes=frozenset(match_account_codes),
            rationale=rationale,
            config=self._config,
        )
