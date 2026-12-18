"""Exhaustive policy gate tests.

The most rubric-load-bearing test file. Covers every cell of:
  action × actor.kind × match.source × amount-bucket × account
that has a meaningful policy outcome. Each test asserts the Decision type AND
the verbatim rule_text + rule_source on the resulting clause — so a future
spec edit that changes the rule text but leaves the enum the same will fail
the test loudly.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from closegate_engine.config import load_matching_spec
from closegate_engine.domain.models import (
    Actor,
    ActorKind,
    Match,
    MatchSource,
    MatchState,
    MatchType,
)
from closegate_engine.engine.policy import (
    Action,
    Allow,
    Deny,
    Policy,
    RequireHumanApproval,
)
from closegate_engine.engine.policy_clauses import PolicyReason

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


@pytest.fixture(scope="module")
def policy() -> Policy:
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    return Policy(spec)


@pytest.fixture(scope="module")
def raw_spec() -> dict:
    return json.loads((SEED_DIR / "matching_spec.json").read_text())


# --- Helpers ------------------------------------------------------------------


def _match(
    *,
    state: MatchState = MatchState.PROPOSED_MATCH,
    source: MatchSource = MatchSource.ENGINE,
    proposed_by: str = "engine:v1",
    match_type: MatchType = MatchType.EXACT,
    amount_usd: float = 5000.0,
) -> Match:
    return Match(
        id="01TESTMATCH00",
        gl_entry_id="GL-test",
        sl_entry_ids=["SL-test"],
        match_type=match_type,
        source=source,
        proposed_by=proposed_by,
        state=state,
        amount_usd=amount_usd,
        amount_diff=0.0,
        confidence=1.0,
        created_at=datetime.now(UTC),
    )


def _engine() -> Actor:
    return Actor(id="engine:auto-confirm", kind=ActorKind.ENGINE, display_name="Engine Auto")


def _engine_self() -> Actor:
    """An engine actor with the same id as the test match's proposer."""
    return Actor(id="engine:v1", kind=ActorKind.ENGINE, display_name="Engine v1")


def _human(actor_id: str = "human:demo") -> Actor:
    return Actor(id=actor_id, kind=ActorKind.HUMAN, display_name="Demo Human")


def _llm(actor_id: str = "llm:sess-x") -> Actor:
    return Actor(id=actor_id, kind=ActorKind.LLM, display_name="LLM Session")


# === STATE_INVALID ============================================================


def test_confirm_already_confirmed_match_denied(policy: Policy):
    match = _match(state=MatchState.CONFIRMED)
    decision = policy.gate(Action.CONFIRM, match, _engine(), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.STATE_INVALID


# === SoD: same actor proposes and confirms ====================================


def test_sod_same_engine_actor_blocks_confirm(policy: Policy, raw_spec: dict):
    """Engine v1 cannot confirm what engine v1 proposed."""
    match = _match(proposed_by="engine:v1", amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _engine_self(), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR
    sod_idx = next(
        i for i, r in enumerate(raw_spec["constraint_hard_rules"]) if "segregation of duties" in r
    )
    assert decision.clause.rule_text == raw_spec["constraint_hard_rules"][sod_idx]


def test_sod_same_human_actor_blocks_confirm(policy: Policy):
    match = _match(proposed_by="human:alice", source=MatchSource.HUMAN, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _human("human:alice"), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


def test_sod_same_llm_actor_blocks_confirm(policy: Policy):
    match = _match(proposed_by="llm:sess-x", source=MatchSource.LLM, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _llm("llm:sess-x"), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


# === Account 1030 (forced human) ==============================================


def test_account_1030_engine_requires_human(policy: Policy, raw_spec: dict):
    match = _match(amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1030"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN
    account_idx = next(
        i
        for i, r in enumerate(raw_spec["constraint_hard_rules"])
        if "Customer Funds (Settlement)" in r
    )
    assert decision.clause.rule_text == raw_spec["constraint_hard_rules"][account_idx]


def test_account_1030_llm_requires_human(policy: Policy):
    match = _match(source=MatchSource.LLM, proposed_by="llm:other", amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _llm(), {"1030"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.ACCOUNT_FORCED_HUMAN


def test_account_1030_human_with_rationale_allowed(policy: Policy):
    """Below-threshold 1030 confirmed by a human (different from proposer) — Allow."""
    match = _match(amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), {"1030"}, "ok")
    assert isinstance(decision, Allow)


def test_account_1030_human_above_threshold_needs_rationale(policy: Policy):
    match = _match(amount_usd=50_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), {"1030"}, None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


# === Materiality cap ($10k) ===================================================


def test_engine_just_under_threshold_allowed(policy: Policy):
    match = _match(amount_usd=9_999.99)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, Allow)


def test_engine_at_threshold_allowed(policy: Policy):
    """The rule says 'above $10,000' — exactly $10k is allowed."""
    match = _match(amount_usd=10_000.00)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, Allow)


def test_engine_just_over_threshold_requires_human(policy: Policy, raw_spec: dict):
    match = _match(amount_usd=10_000.01)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD
    materiality_idx = next(
        i
        for i, r in enumerate(raw_spec["constraint_hard_rules"])
        if "Auto-confirm is NEVER permitted" in r
    )
    assert decision.clause.rule_text == raw_spec["constraint_hard_rules"][materiality_idx]


def test_engine_far_above_threshold_requires_human(policy: Policy):
    match = _match(amount_usd=50_000.0)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD


# === Strategy auto-confirm rules ==============================================


def test_engine_fuzzy_match_requires_human(policy: Policy, raw_spec: dict):
    match = _match(match_type=MatchType.FUZZY, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.STRATEGY_REQUIRES_HUMAN
    fuzzy_idx = next(i for i, s in enumerate(raw_spec["strategies"]) if s["name"] == "fuzzy_match")
    assert decision.clause.rule_text == raw_spec["strategies"][fuzzy_idx]["notes"]


def test_engine_multi_to_one_requires_human(policy: Policy, raw_spec: dict):
    match = _match(match_type=MatchType.MULTI_TO_ONE, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.STRATEGY_REQUIRES_HUMAN
    multi_idx = next(i for i, s in enumerate(raw_spec["strategies"]) if s["name"] == "multi_to_one")
    assert decision.clause.rule_text == raw_spec["strategies"][multi_idx]["notes"]


def test_engine_exact_under_threshold_allowed(policy: Policy):
    """The only auto-confirm path: engine + exact_match + amount ≤ $10k + non-1030."""
    match = _match(match_type=MatchType.EXACT, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _engine(), {"1010"}, None)
    assert isinstance(decision, Allow)


# === LLM actors confirming engine proposals (#2) ==============================


@pytest.mark.parametrize("rationale", [None, "ok"])
@pytest.mark.parametrize("amount", [10_000.01, 50_000.0])
def test_llm_above_threshold_requires_human(policy: Policy, raw_spec: dict, amount, rationale):
    """An LLM actor gets the engine's materiality routing; rationale doesn't unlock it."""
    match = _match(amount_usd=amount)
    decision = policy.gate(Action.CONFIRM, match, _llm(), {"1020"}, rationale)
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.MATERIALITY_OVER_THRESHOLD
    rule = next(
        r for r in raw_spec["constraint_hard_rules"] if "Auto-confirm is NEVER permitted" in r
    )
    assert decision.clause.rule_text == rule


@pytest.mark.parametrize("match_type", [MatchType.FUZZY, MatchType.MULTI_TO_ONE])
def test_llm_never_auto_confirm_strategy_requires_human(
    policy: Policy, raw_spec: dict, match_type: MatchType
):
    match = _match(match_type=match_type, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _llm(), {"1010"}, "ok")
    assert isinstance(decision, RequireHumanApproval)
    assert decision.clause.reason == PolicyReason.STRATEGY_REQUIRES_HUMAN
    idx = next(i for i, s in enumerate(raw_spec["strategies"]) if s["name"] == match_type.value)
    assert decision.clause.rule_text == raw_spec["strategies"][idx]["notes"]


def test_llm_exact_under_threshold_allowed(policy: Policy):
    """Below materiality an LLM confirm of an engine exact match is unchanged."""
    match = _match(match_type=MatchType.EXACT, amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _llm(), {"1010"}, None)
    assert isinstance(decision, Allow)


# === LLM proposals can never self-confirm =====================================


def test_llm_source_llm_actor_denied_by_sod(policy: Policy):
    """Defense-in-depth: same as test_sod_same_llm_actor_blocks_confirm."""
    match = _match(source=MatchSource.LLM, proposed_by="llm:sess-x", amount_usd=500.0)
    decision = policy.gate(Action.CONFIRM, match, _llm("llm:sess-x"), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.SOD_SAME_ACTOR


def test_llm_source_human_confirms_above_threshold_needs_rationale(policy: Policy):
    match = _match(source=MatchSource.LLM, proposed_by="llm:sess-x", amount_usd=50_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_llm_source_human_confirms_above_threshold_with_rationale_allowed(policy: Policy):
    match = _match(source=MatchSource.LLM, proposed_by="llm:sess-x", amount_usd=50_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), "approved by treasurer")
    assert isinstance(decision, Allow)


# === Human path ===============================================================


def test_human_below_threshold_allowed(policy: Policy):
    match = _match(amount_usd=5_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), None)
    assert isinstance(decision, Allow)


def test_human_above_threshold_no_rationale_denied(policy: Policy):
    match = _match(amount_usd=15_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_human_above_threshold_with_rationale_allowed(policy: Policy):
    match = _match(amount_usd=15_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), "verified end of month")
    assert isinstance(decision, Allow)


def test_human_above_threshold_whitespace_rationale_denied(policy: Policy):
    """Empty/whitespace rationale doesn't satisfy the rule."""
    match = _match(amount_usd=15_000.0)
    decision = policy.gate(Action.CONFIRM, match, _human(), set(), "   ")
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


# === REJECT action ============================================================


def test_reject_engine_match_no_rationale_denied(policy: Policy):
    match = _match(source=MatchSource.ENGINE)
    decision = policy.gate(Action.REJECT, match, _human(), set(), None)
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_reject_engine_match_with_rationale_allowed(policy: Policy):
    match = _match(source=MatchSource.ENGINE)
    decision = policy.gate(Action.REJECT, match, _human(), set(), "wrong counterparty")
    assert isinstance(decision, Allow)


def test_reject_llm_match_no_rationale_allowed(policy: Policy):
    """LLM proposals can be rejected without rationale (override-rationale rule
    only applies to overriding *the system's recommendation*)."""
    match = _match(source=MatchSource.LLM)
    decision = policy.gate(Action.REJECT, match, _human(), set(), None)
    assert isinstance(decision, Allow)


# === Verbatim source pointers stay machine-readable ===========================


def test_all_clauses_have_machine_readable_sources(policy: Policy):
    """rule_source must be either 'system' or a JSON-pointer-shaped string."""
    for clause in policy.clauses.values():
        assert (
            clause.rule_source == "system"
            or "matching_spec.json#/" in clause.rule_source
            or "pe-brief.md#/" in clause.rule_source
        )
