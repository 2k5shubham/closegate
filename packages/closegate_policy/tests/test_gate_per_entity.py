"""Per-entity policy override tests for the gate (M7 A.7).

When a match carries an `entity_id` and the PolicyConfig has a
matching entry in `entity_materiality_overrides`, the gate uses the
per-entity threshold instead of the global default. This is what
makes multi-jurisdiction policy work — JP sub at ¥1M doesn't need a
controller override every time JP transactions cross the US $10K bar.
"""

from __future__ import annotations

from decimal import Decimal

from closegate_policy.gate import (
    Action,
    ActorContext,
    Allow,
    Deny,
    MatchContext,
    PolicyClause,
    PolicyConfig,
    PolicyReason,
    RequireHumanApproval,
    evaluate,
)


def _clause(reason: PolicyReason, text: str = "rule text") -> PolicyClause:
    return PolicyClause(reason=reason, rule_text=text, rule_source="test")


def _config(
    *,
    materiality: str = "10000",
    entity_overrides: dict[str, str] | None = None,
) -> PolicyConfig:
    """PolicyConfig with optional per-entity materiality overrides."""
    overrides = {
        eid: Decimal(amount)
        for eid, amount in (entity_overrides or {}).items()
    }
    return PolicyConfig(
        materiality_threshold_usd=Decimal(materiality),
        always_human_accounts=frozenset({"1030"}),
        no_auto_confirm_match_types=frozenset({"fuzzy_match", "multi_to_one"}),
        clauses={r: _clause(r, f"clause:{r.value}") for r in PolicyReason},
        strategy_clauses_by_match_type={},
        entity_materiality_overrides=overrides,
    )


def _match(
    *,
    amount_usd: str = "500",
    entity_id: str | None = None,
    match_type: str = "exact_match",
) -> MatchContext:
    return MatchContext(
        match_id="MATCH-1",
        state="PROPOSED_MATCH",
        proposed_by="engine:v1",
        source="engine",
        match_type=match_type,
        amount_usd=Decimal(amount_usd),
        entity_id=entity_id,
    )


def _engine() -> ActorContext:
    return ActorContext(id="engine:auto-confirm", kind="engine")


def _human(id: str = "human:alice") -> ActorContext:
    return ActorContext(id=id, kind="human")


# --- No override → global threshold applies --------------------------------


def test_match_with_no_entity_id_uses_global_threshold():
    """Existing M0–M6 behaviour: no entity_id → global threshold."""
    # 50k > global 10k → engine confirm requires HITL
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000", entity_id=None),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(materiality="10000"),
    )
    assert isinstance(decision, RequireHumanApproval)


def test_match_with_unknown_entity_falls_back_to_global():
    """An entity_id not present in overrides → global threshold."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000", entity_id="unknown-sub"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(
            materiality="10000",
            entity_overrides={"us-parent": "100000"},  # different entity
        ),
    )
    # 50k > global 10k → still requires HITL
    assert isinstance(decision, RequireHumanApproval)


# --- Per-entity higher threshold relaxes engine auto-confirm ---------------


def test_per_entity_higher_threshold_allows_engine_auto_confirm():
    """JP sub at ¥1M (~$6,500) treats $50K equivalent as 'small' — auto-confirm.

    In reality the JP threshold would be in JPY; this test uses USD for
    simplicity but the relaxation behaviour is the same: when the
    entity's override threshold is *higher* than the global, engine
    can auto-confirm amounts that would normally hit HITL.
    """
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="50000", entity_id="us-parent"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(
            materiality="10000",
            entity_overrides={"us-parent": "100000"},
        ),
    )
    assert isinstance(decision, Allow)


# --- Per-entity LOWER threshold tightens engine auto-confirm ---------------


def test_per_entity_lower_threshold_tightens_engine_auto_confirm():
    """IN sub at ₹500K (~$6K) treats $8K as 'over' — even though global is $10K.

    Lower-threshold case: an amount BELOW the global default but ABOVE
    the entity override must still route to HITL. This is the case that
    matters most for low-threshold subs — every transaction over the
    local bar should be human-reviewed.
    """
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="in-sub"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=_config(
            materiality="10000",
            entity_overrides={"in-sub": "6000"},
        ),
    )
    assert isinstance(decision, RequireHumanApproval)


# --- Human rationale requirement honours the per-entity threshold ----------


def test_human_above_entity_threshold_requires_rationale():
    """Human can cross the per-entity bar only with a rationale."""
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="in-sub"),
        actor=_human(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,  # missing
        config=_config(
            materiality="10000",
            entity_overrides={"in-sub": "6000"},
        ),
    )
    # Even though 8000 < global 10000, IN sub's threshold is 6000 → rationale required
    assert isinstance(decision, Deny)
    assert decision.clause.reason == PolicyReason.MISSING_RATIONALE


def test_human_above_entity_threshold_with_rationale_allowed():
    decision = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="in-sub"),
        actor=_human(),
        match_account_codes=frozenset({"1110"}),
        rationale="quarterly intercompany invoice — verified",
        config=_config(
            materiality="10000",
            entity_overrides={"in-sub": "6000"},
        ),
    )
    assert isinstance(decision, Allow)


# --- Multi-entity scenario (the multi-jurisdiction case) -------------------


def test_multi_entity_thresholds_route_independently():
    """US $10K, JP ¥1M (=$6.7K), IN ₹500K (=$6K) — three different bars.

    Smoke test for the multi-jurisdiction workflow: the same gate
    config drives different decisions depending on entity_id alone.
    """
    config = _config(
        materiality="10000",
        entity_overrides={
            "jp-sub": "6700",   # JPY 1M in USD equivalent
            "in-sub": "6000",   # INR 500K in USD equivalent
            "us-parent": "10000",
        },
    )
    # $8K transaction in US — below threshold → auto-confirm allowed
    us = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="us-parent"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=config,
    )
    assert isinstance(us, Allow)

    # Same $8K transaction in JP — above ¥1M equiv → HITL
    jp = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="jp-sub"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=config,
    )
    assert isinstance(jp, RequireHumanApproval)

    # Same $8K transaction in IN — above ₹500K equiv → HITL
    in_ = evaluate(
        action=Action.CONFIRM,
        match=_match(amount_usd="8000", entity_id="in-sub"),
        actor=_engine(),
        match_account_codes=frozenset({"1110"}),
        rationale=None,
        config=config,
    )
    assert isinstance(in_, RequireHumanApproval)
