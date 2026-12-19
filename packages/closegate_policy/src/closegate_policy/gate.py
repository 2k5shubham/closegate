"""The policy chokepoint — pure function over duck-typed contexts.

This is the headline contribution of `closegate_policy`. The engine's
`closegate_engine.engine.policy.Policy` is now a thin adapter that:

1. Adapts its Pydantic ``Match`` + ``Actor`` into the duck-typed
   :class:`MatchContext` + :class:`ActorContext` below
2. Carries a :class:`PolicyConfig` built once at construction
3. Delegates to :func:`evaluate`

Workflow packages (M3 AP 3-way match, future AR cash app) can now use
the same gate without importing the engine — they construct their own
contexts and call :func:`evaluate` directly.

The decision matrix preserved exactly from the engine-internal form:

  action=CONFIRM
    state != PROPOSED_MATCH                                 -> Deny(STATE_INVALID)
    proposed_by == actor.id                                 -> Deny(SOD_SAME_ACTOR)
    any account in always_human_accounts:
      actor.kind != human                                   -> RequireHumanApproval(ACCOUNT_FORCED_HUMAN)
    actor.kind != human and amount_usd > materiality        -> RequireHumanApproval(MATERIALITY_OVER_THRESHOLD)
    actor.kind != human and match_type in no_auto_confirm   -> RequireHumanApproval(STRATEGY_REQUIRES_HUMAN)
    source == llm and actor.kind == llm                     -> Deny(SOD_SAME_ACTOR) [defense in depth]
    amount_usd > materiality and not rationale              -> Deny(MISSING_RATIONALE)

  action=REJECT
    any account in always_human_accounts:
      actor.kind != human                                   -> RequireHumanApproval(ACCOUNT_FORCED_HUMAN)
    actor.kind != human and amount_usd > materiality        -> RequireHumanApproval(MATERIALITY_OVER_THRESHOLD)
    source == engine and not rationale                      -> Deny(MISSING_RATIONALE)

  action=PROPOSE                                            -> Allow
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from closegate_policy.clauses import PolicyClause, PolicyReason

# ---------------------------------------------------------------------------
# Action + Decision vocabulary
# ---------------------------------------------------------------------------


class Action(str, Enum):
    PROPOSE = "PROPOSE"
    CONFIRM = "CONFIRM"
    REJECT = "REJECT"


@dataclass(frozen=True)
class Allow:
    """The gate allows the action; the caller proceeds with the mutation."""


@dataclass(frozen=True)
class RequireHumanApproval:
    """The gate routes to HITL; the caller surfaces an approval envelope.

    The ``clause`` carries the verbatim policy rule text that triggered
    the routing — auditors quote this on every blocked event.
    """

    clause: PolicyClause


@dataclass(frozen=True)
class Deny:
    """The gate blocks the action outright; the caller raises a violation
    envelope and writes a POLICY_VIOLATION audit row."""

    clause: PolicyClause


Decision = Allow | RequireHumanApproval | Deny


# ---------------------------------------------------------------------------
# Boundary contexts — duck-typed alternatives to engine Pydantic models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MatchContext:
    """Boundary type — adapts whatever Match-like record into gate input.

    The engine's ``closegate_engine.engine.policy.Policy.gate()`` builds
    one of these from its Pydantic ``Match``. Workflow packages with
    different record shapes do the same adaptation.

    ``entity_id`` is optional. When set, the gate looks up per-entity
    overrides on the :class:`PolicyConfig` (materiality threshold) and
    uses them in place of the global default. Multi-jurisdiction
    deployments set this from the GL entry's owning entity.
    """

    match_id: str
    state: str  # MatchState name, e.g. "PROPOSED_MATCH"
    proposed_by: str  # Actor id of whoever proposed
    source: str  # "engine" | "llm" | "human"
    match_type: str  # e.g. "exact_match", "fuzzy_match", "multi_to_one"
    amount_usd: Decimal
    entity_id: str | None = None


@dataclass(frozen=True)
class ActorContext:
    """Boundary type — adapts an Actor record into gate input."""

    id: str
    kind: str  # "human" | "engine" | "llm"


@dataclass(frozen=True)
class PolicyConfig:
    """Static policy parameters extracted from policy.yaml at startup.

    The gate is a pure function of (action, match, actor, accounts,
    rationale, config). Construct one of these once when the policy
    file loads; pass it into every :func:`evaluate` call.

    `strategy_clauses_by_match_type` carries the per-match-type clause
    that fires for STRATEGY_REQUIRES_HUMAN — the verbatim text varies
    by strategy so it must be built at config time, not hardcoded here.

    `entity_materiality_overrides` is a per-entity-id map of materiality
    thresholds that override the global default for matches whose
    :attr:`MatchContext.entity_id` is set. Multi-jurisdiction
    deployments (US parent ${'$'}10K, JP sub ¥1M, IN sub ₹500K)
    populate this from the entities section of policy.yaml; single-
    entity deployments leave it empty and the global threshold applies.
    """

    materiality_threshold_usd: Decimal
    always_human_accounts: frozenset[str]
    no_auto_confirm_match_types: frozenset[str]
    clauses: dict[PolicyReason, PolicyClause]
    strategy_clauses_by_match_type: dict[str, PolicyClause]
    entity_materiality_overrides: dict[str, Decimal] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# The pure function
# ---------------------------------------------------------------------------

# Constants for the actor-kind values — we accept strings here so the gate
# is decoupled from any specific ActorKind enum (engine has its own).
_HUMAN = "human"
_ENGINE = "engine"
_LLM = "llm"
_PROPOSED_MATCH = "PROPOSED_MATCH"
_LLM_SOURCE = "llm"
_ENGINE_SOURCE = "engine"


def _effective_materiality(match: MatchContext, config: PolicyConfig) -> Decimal:
    """Resolve the materiality threshold for this match.

    Per-entity override wins when the match carries an `entity_id` AND
    that id has an entry in `config.entity_materiality_overrides`.
    Otherwise the global `materiality_threshold_usd` applies.

    The override mechanism is what makes multi-jurisdiction policy work
    — JP sub at ¥1M shouldn't compare against the US parent's $10K when
    the gate decides whether to require HITL. Without per-entity
    routing, a controller-tier override would be needed for every JP
    transaction over $10K but under ¥1M, which is the wrong control
    posture.
    """
    if match.entity_id is None:
        return config.materiality_threshold_usd
    return config.entity_materiality_overrides.get(
        match.entity_id, config.materiality_threshold_usd
    )


def evaluate(
    *,
    action: Action,
    match: MatchContext,
    actor: ActorContext,
    match_account_codes: frozenset[str] | set[str],
    rationale: str | None,
    config: PolicyConfig,
) -> Decision:
    """Apply the policy gate. Pure function — no I/O, no side effects.

    The decision matrix is the SOX-relevant chokepoint. Modifying this
    function changes the meaning of every audit row produced after; do
    not change it without updating the eval harness's policy-enforcement
    dimension to match.
    """

    if action == Action.CONFIRM:
        # 1. Validity — only PROPOSED_MATCH can be confirmed.
        if match.state != _PROPOSED_MATCH:
            return Deny(config.clauses[PolicyReason.STATE_INVALID])

        # 2. SoD — proposer ≠ confirmer. The defining check.
        if match.proposed_by == actor.id:
            return Deny(config.clauses[PolicyReason.SOD_SAME_ACTOR])

        # 3. Account-level forced human review (e.g. customer funds).
        accounts_set = frozenset(match_account_codes)
        if (accounts_set & config.always_human_accounts) and actor.kind != _HUMAN:
            return RequireHumanApproval(config.clauses[PolicyReason.ACCOUNT_FORCED_HUMAN])

        # 4. Materiality cap on non-human confirms (engine and llm actors).
        # Per-entity override applies when the match carries an entity_id
        # with a custom threshold; otherwise the global default kicks in.
        threshold = _effective_materiality(match, config)
        if actor.kind != _HUMAN and match.amount_usd > threshold:
            return RequireHumanApproval(config.clauses[PolicyReason.MATERIALITY_OVER_THRESHOLD])

        # 5. Strategies the spec says never auto-confirm (non-human actors).
        if actor.kind != _HUMAN and match.match_type in config.no_auto_confirm_match_types:
            # Per-match-type strategy clause; falls back to the generic
            # STRATEGY_REQUIRES_HUMAN if the specific one wasn't built.
            clause = config.strategy_clauses_by_match_type.get(
                match.match_type,
                config.clauses[PolicyReason.STRATEGY_REQUIRES_HUMAN],
            )
            return RequireHumanApproval(clause)

        # 6. LLM-source can never self-confirm (defense in depth; (2) catches this).
        if match.source == _LLM_SOURCE and actor.kind == _LLM:
            return Deny(config.clauses[PolicyReason.SOD_SAME_ACTOR])

        # 7. Above-materiality human confirms need rationale.
        # Re-use the per-entity threshold from step 4 — humans get the
        # same materiality bar engines do, just allowed to cross it
        # with a recorded rationale.
        if match.amount_usd > threshold and not (rationale and rationale.strip()):
            return Deny(config.clauses[PolicyReason.MISSING_RATIONALE])

        return Allow()

    if action == Action.REJECT:
        # Discounting a match is a decision about the books too (#85): the
        # same account-level and materiality routing CONFIRM applies to
        # non-human actors applies here, whatever rationale they give.
        accounts_set = frozenset(match_account_codes)
        if (accounts_set & config.always_human_accounts) and actor.kind != _HUMAN:
            return RequireHumanApproval(config.clauses[PolicyReason.ACCOUNT_FORCED_HUMAN])
        if actor.kind != _HUMAN and match.amount_usd > _effective_materiality(match, config):
            return RequireHumanApproval(config.clauses[PolicyReason.MATERIALITY_OVER_THRESHOLD])

        # Override of an engine match — rationale required.
        if match.source == _ENGINE_SOURCE and not (rationale and rationale.strip()):
            return Deny(config.clauses[PolicyReason.MISSING_RATIONALE])
        return Allow()

    # PROPOSE has no gate beyond identity+entry-existence; the caller
    # validates those before reaching the gate.
    return Allow()


__all__ = [
    "Action",
    "ActorContext",
    "Allow",
    "Decision",
    "Deny",
    "MatchContext",
    "PolicyConfig",
    "RequireHumanApproval",
    "evaluate",
]
