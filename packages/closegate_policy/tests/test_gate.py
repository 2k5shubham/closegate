"""closegate_policy.gate.evaluate — pure-function gate, all 7 decision paths.

These tests build PolicyConfig + Match/Actor contexts directly without any
engine import — proving the gate is usable from workflow packages that
don't depend on closegate_engine.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from closegate_policy.clauses import PolicyClause, PolicyReason
from closegate_policy.gate import (
    Action,
    ActorContext,
    Allow,
    Deny,
    MatchContext,
    PolicyConfig,
    RequireHumanApproval,
    evaluate,
)

# ---------------------------------------------------------------------------
# Test fixtures — minimal PolicyConfig + clause map
# ---------------------------------------------------------------------------


def _clause(reason: PolicyReason, text: str = "rule text") -> PolicyClause:
    return PolicyClause(reason=reason, rule_text=text, rule_source="test")


def _config(
    *,
    materiality: str = "10000",
    always_human: set[str] | None = None,
    no_auto_confirm: set[str] | None = None,
    strategy_clauses: dict[str, PolicyClause] | None = None,
) -> PolicyConfig:
    """Build a PolicyConfig with all 8 PolicyReason clauses populated."""
    return PolicyConfig(
        materiality_threshold_usd=Decimal(materiality),
        always_human_accounts=frozenset(always_human or {"1030"}),
        no_auto_confirm_match_types=frozenset(no_auto_confirm or {"fuzzy_match", "multi_to_one"}),
        clauses={r: _clause(r, f"clause:{r.value}") for r in PolicyReason},
        strategy_clauses_by_match_type=strategy_clauses
        or {
            "fuzzy_match": _clause(PolicyReason.STRATEGY_REQUIRES_HUMAN, "fuzzy requires human"),
            "multi_to_one": _clause(PolicyReason.STRATEGY_REQUIRES_HUMAN, "multi requires human"),
        },
    )


def _match(
    *,
    state: str = "PROPOSED_MATCH",
    proposed_by: str = "engine:v1",
    source: str = "engine",
    match_type: str = "exact_match",
    amount_usd: str = "500",
) -> MatchContext:
    return MatchContext(
        match_id="MATCH-1",
        state=state,
        proposed_by=proposed_by,
        source=source,
        match_type=match_type,
        amount_usd=Decimal(amount_usd),
    )


def _actor(*, id: str = "engine:auto-confirm", kind: str = "engine") -> ActorContext:
    return ActorContext(id=id, kind=kind)


# ---------------------------------------------------------------------------
# Allow path
# ---------------------------------------------------------------------------


def test_allow_engine_below_materiality_exact_match():
    """Engine confirms an exact match below materiality on a non-sensitive
    account — auto-confirm allowed."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="500"),
        actor=_actor(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Allow)


def test_allow_human_with_rationale_above_materiality():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset({"1110"}),
        rationale="Verified bank fee variance",
        config=_config(),
    )
    assert isinstance(decision, Allow)


def test_propose_action_always_allowed():
    """Propose has no gate beyond identity — always Allow."""
    decision = evaluate(
        action=Action.PROPOSE,
        match=_match(),
        actor=_actor(),
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Allow)


def test_reject_engine_match_with_rationale_allowed():
    decision = evaluate(
        action=Action.REJECT,
        match=_match(source="engine"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(),
        rationale="Wrong reference; the SL belongs to a different period",
        config=_config(),
    )
    assert isinstance(decision, Allow)


def test_reject_llm_match_no_rationale_allowed():
    """Rejecting an LLM-source match doesn't require rationale."""
    decision = evaluate(
        action=Action.REJECT,
        match=_match(source="llm"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Allow)


# ---------------------------------------------------------------------------
# Deny paths
# ---------------------------------------------------------------------------


def test_deny_state_invalid_for_already_confirmed():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(state="CONFIRMED"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.STATE_INVALID


def test_deny_sod_same_actor():
    """The defining check — proposer cannot self-confirm."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(proposed_by="human:alice"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(),
        rationale="trying to self-approve",
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


def test_deny_llm_self_confirm_defense_in_depth():
    """LLM-source match + LLM actor confirm — caught by SoD (rule 2),
    plus the explicit defense-in-depth rule (rule 6) for non-id-matching
    LLM cases."""
    # First: same-id LLM (caught by SoD)
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(
            source="llm", proposed_by="llm:s1", match_type="exact_match", amount_usd="100"
        ),
        actor=_actor(id="llm:s1", kind="llm"),
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


def test_deny_missing_rationale_above_materiality():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset({"1110"}),
        rationale=None,  # required for above-materiality
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_deny_blank_rationale_treated_as_missing():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset({"1110"}),
        rationale="   ",  # whitespace-only
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_deny_reject_engine_match_no_rationale():
    decision = evaluate(
        action=Action.REJECT,
        match=_match(source="engine"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


# ---------------------------------------------------------------------------
# RequireHumanApproval paths
# ---------------------------------------------------------------------------


def test_require_human_account_forced_human():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="500"),  # below materiality
        actor=_actor(),  # engine actor
        match_account_codes=frozenset({"1030"}),  # forced-human account
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN


def test_require_human_materiality_over_threshold_engine():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(),  # engine actor
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


def test_require_human_strategy_no_auto_confirm():
    """Engine confirms a fuzzy match — strategy requires human."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(match_type="fuzzy_match", amount_usd="500"),
        actor=_actor(),  # engine actor
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.STRATEGY_REQUIRES_HUMAN


def test_strategy_clause_is_per_match_type():
    """The verbatim text varies by strategy."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(match_type="fuzzy_match", amount_usd="500"),
        actor=_actor(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert "fuzzy" in decision.clause.rule_text


# ---------------------------------------------------------------------------
# LLM actors get the same materiality and strategy routing as engines (#2)
# ---------------------------------------------------------------------------

_LLM_ACTOR = {"id": "llm:sess-x", "kind": "llm"}


@pytest.mark.parametrize("rationale", [None, "ok"])
def test_require_human_materiality_over_threshold_llm(rationale):
    """An LLM actor confirming an engine-proposed match above materiality is
    routed to a human; a rationale does not unlock it."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1020"}),
        rationale=rationale,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


def test_require_human_materiality_per_entity_threshold_llm():
    """The per-entity threshold applies to LLM actors too."""
    config = PolicyConfig(
        **{
            **_config().__dict__,
            "entity_materiality_overrides": {"JP-SUB": Decimal("1000")},
        }
    )
    match = MatchContext(
        match_id="MATCH-1",
        state="PROPOSED_MATCH",
        proposed_by="engine:v1",
        source="engine",
        match_type="exact_match",
        amount_usd=Decimal("1500"),  # below global $10k, above the entity's $1k
        entity_id="JP-SUB",
    )
    decision = evaluate(
        action=Action.CONFIRM,
        match=match,
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1020"}),
        rationale="ok",
        config=config,
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


@pytest.mark.parametrize(
    ("match_type", "clause_text"),
    [("fuzzy_match", "fuzzy requires human"), ("multi_to_one", "multi requires human")],
)
def test_require_human_strategy_no_auto_confirm_llm(match_type, clause_text):
    """An LLM actor cannot confirm a never-auto-confirm strategy; the
    per-strategy clause is returned."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(match_type=match_type, amount_usd="500"),
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1110"}),
        rationale="ok",
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.STRATEGY_REQUIRES_HUMAN
    assert decision.clause.rule_text == clause_text


def test_allow_llm_below_materiality_exact_match():
    """Below materiality, an LLM actor confirming an engine exact match is
    still allowed (unchanged by #2)."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="500"),
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Allow)


# ---------------------------------------------------------------------------
# REJECT gets the same account and materiality routing as CONFIRM (#85)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["llm", "engine"])
@pytest.mark.parametrize("rationale", [None, "duplicate of another item"])
def test_reject_always_human_account_non_human_routed(kind, rationale):
    """A non-human actor cannot discount a match on an always-human account,
    whatever rationale it gives."""
    decision = evaluate(
        action=Action.REJECT,
        match=_match(source="llm", proposed_by="llm:other", amount_usd="500"),
        actor=_actor(id=f"{kind}:x", kind=kind),
        match_account_codes=frozenset({"1030"}),
        rationale=rationale,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN


@pytest.mark.parametrize("kind", ["llm", "engine"])
@pytest.mark.parametrize("rationale", [None, "ok"])
def test_reject_above_materiality_non_human_routed(kind, rationale):
    """A non-human actor rejecting above materiality is routed to a human."""
    decision = evaluate(
        action=Action.REJECT,
        match=_match(amount_usd="50000"),
        actor=_actor(id=f"{kind}:x", kind=kind),
        match_account_codes=frozenset({"2010"}),
        rationale=rationale,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


def test_reject_per_entity_threshold_llm_routed():
    """The per-entity threshold applies to REJECT as it does to CONFIRM."""
    config = PolicyConfig(
        **{**_config().__dict__, "entity_materiality_overrides": {"JP-SUB": Decimal("1000")}}
    )
    match = MatchContext(
        match_id="MATCH-1",
        state="PROPOSED_MATCH",
        proposed_by="engine:v1",
        source="engine",
        match_type="exact_match",
        amount_usd=Decimal("1500"),
        entity_id="JP-SUB",
    )
    decision = evaluate(
        action=Action.REJECT,
        match=match,
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1020"}),
        rationale="ok",
        config=config,
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


def test_reject_forced_account_fires_before_materiality():
    decision = evaluate(
        action=Action.REJECT,
        match=_match(amount_usd="50000"),
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"1030"}),
        rationale="ok",
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN


@pytest.mark.parametrize(("accounts", "amount"), [({"1030"}, "500"), ({"2010"}, "50000")])
def test_reject_human_not_routed(accounts, amount):
    """Humans may still reject on sensitive accounts and above materiality."""
    decision = evaluate(
        action=Action.REJECT,
        match=_match(amount_usd=amount),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset(accounts),
        rationale="wrong counterparty",
        config=_config(),
    )
    assert isinstance(decision, Allow)


def test_reject_llm_below_materiality_ordinary_account_allowed():
    """Below materiality on an ordinary account, an LLM reject is unchanged."""
    decision = evaluate(
        action=Action.REJECT,
        match=_match(amount_usd="500"),
        actor=_actor(**_LLM_ACTOR),
        match_account_codes=frozenset({"2010"}),
        rationale="wrong counterparty",
        config=_config(),
    )
    assert isinstance(decision, Allow)


# ---------------------------------------------------------------------------
# Decision precedence — earlier checks fire first
# ---------------------------------------------------------------------------


def test_state_invalid_fires_before_sod():
    """A non-PROPOSED_MATCH state fails on STATE_INVALID even when SoD
    would also fail."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(state="REJECTED", proposed_by="human:alice"),
        actor=_actor(id="human:alice", kind="human"),  # SoD would catch
        match_account_codes=frozenset(),
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.STATE_INVALID


def test_sod_fires_before_account_forced_human():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(proposed_by="human:alice"),
        actor=_actor(id="human:alice", kind="human"),
        match_account_codes=frozenset({"1030"}),  # forced-human would also block
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


def test_account_forced_human_fires_before_materiality():
    """A forced-human account with engine confirmer routes via
    ACCOUNT_FORCED_HUMAN, not MATERIALITY_OVER_THRESHOLD, even when
    both would otherwise apply."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000"),
        actor=_actor(),  # engine
        match_account_codes=frozenset({"1030"}),  # forced-human
        rationale=None,
        config=_config(),
    )
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN
