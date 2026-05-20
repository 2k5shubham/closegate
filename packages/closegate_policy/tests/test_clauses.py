"""closegate_policy.clauses — verbatim PolicyReason + PolicyClause + builders.

Importable without closegate_engine: the structural-typed `_SpecLike` protocol
keeps this module dep-free from a back-edge to the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from closegate_policy.clauses import (
    PolicyClause,
    PolicyReason,
    build_policy_clauses,
    strategy_clause,
)


@dataclass
class _Strategy:
    """Minimal duck-type for build_policy_clauses' _StrategyLike."""

    name: str
    description: str
    notes: str | None = None


@dataclass
class _Spec:
    """Minimal duck-type for build_policy_clauses' _SpecLike."""

    constraint_hard_rules: list[str]
    override_policy: str
    strategies: list[_Strategy] = field(default_factory=list)


def _sample_spec() -> _Spec:
    return _Spec(
        constraint_hard_rules=[
            "Auto-confirm is NEVER permitted for matches above $10,000.",
            "The same agent must not violate segregation of duties.",
            "Matches involving the Customer Funds (Settlement) account always require human review.",
        ],
        override_policy="LLM-proposed matches require human confirmation.",
        strategies=[
            _Strategy(name="exact_match", description="Same key.", notes=None),
            _Strategy(
                name="fuzzy_match",
                description="Within tolerance.",
                notes="Always requires human review.",
            ),
        ],
    )


# --- PolicyClause shape ------------------------------------------------------


def test_policy_clause_to_payload():
    c = PolicyClause(
        reason=PolicyReason.SOD_SAME_ACTOR,
        rule_text="No double-acting.",
        rule_source="policy.yaml#/rules/sod",
    )
    assert c.to_payload() == {
        "reason": "SOD_SAME_ACTOR",
        "rule_text": "No double-acting.",
        "rule_source": "policy.yaml#/rules/sod",
    }


# --- build_policy_clauses ----------------------------------------------------


def test_build_policy_clauses_returns_all_reasons():
    spec = _sample_spec()
    clauses = build_policy_clauses(spec)
    expected = set(PolicyReason)
    assert set(clauses.keys()) == expected


def test_materiality_clause_verbatim_from_spec():
    spec = _sample_spec()
    clauses = build_policy_clauses(spec)
    c = clauses[PolicyReason.MATERIALITY_OVER_THRESHOLD]
    assert c.rule_text == spec.constraint_hard_rules[0]
    assert c.rule_source.endswith("/0")


def test_sod_clause_verbatim_from_spec():
    spec = _sample_spec()
    clauses = build_policy_clauses(spec)
    c = clauses[PolicyReason.SOD_SAME_ACTOR]
    assert c.rule_text == spec.constraint_hard_rules[1]
    assert c.rule_source.endswith("/1")


def test_account_clause_verbatim_from_spec():
    spec = _sample_spec()
    clauses = build_policy_clauses(spec)
    c = clauses[PolicyReason.ACCOUNT_FORCED_HUMAN]
    assert "Customer Funds (Settlement)" in c.rule_text
    assert c.rule_source.endswith("/2")


def test_drift_raises_when_needle_missing():
    spec = _Spec(
        constraint_hard_rules=["unrelated rule text"],
        override_policy="x",
        strategies=[],
    )
    with pytest.raises(ValueError, match="policy drift"):
        build_policy_clauses(spec)


# --- strategy_clause ---------------------------------------------------------


def test_strategy_clause_returns_notes_when_present():
    spec = _sample_spec()
    c = strategy_clause(spec, "fuzzy_match")
    assert c.rule_text == "Always requires human review."
    assert c.rule_source == "matching_spec.json#/strategies/1/notes"


def test_strategy_clause_falls_back_to_description_when_no_notes():
    spec = _sample_spec()
    c = strategy_clause(spec, "exact_match")
    assert c.rule_text == "Same key."


def test_strategy_clause_unknown_raises():
    spec = _sample_spec()
    with pytest.raises(ValueError, match="no strategy named"):
        strategy_clause(spec, "fictitious_match")
