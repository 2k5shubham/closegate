"""Verbatim text discipline — every PolicyClause's rule_text round-trips to seed/.

A PolicyReason that points at matching_spec.json#/constraint_hard_rules/N must
have rule_text that is byte-equal to constraint_hard_rules[N] in the seed file.
Same for override_policy and strategy notes.
"""

from __future__ import annotations

import json
from pathlib import Path

from closegate_engine.config import load_matching_spec
from closegate_engine.domain.models import MatchType
from closegate_engine.engine.policy_clauses import (
    PolicyReason,
    build_policy_clauses,
    strategy_clause,
)

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


def _raw():
    return json.loads((SEED_DIR / "matching_spec.json").read_text())


def test_materiality_clause_byte_equal_to_seed():
    raw = _raw()
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    clauses = build_policy_clauses(spec)
    clause = clauses[PolicyReason.MATERIALITY_OVER_THRESHOLD]
    pointer = int(clause.rule_source.split("/")[-1])
    assert clause.rule_text == raw["constraint_hard_rules"][pointer]
    assert "Auto-confirm is NEVER permitted" in clause.rule_text


def test_sod_clause_byte_equal_to_seed():
    raw = _raw()
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    clauses = build_policy_clauses(spec)
    clause = clauses[PolicyReason.SOD_SAME_ACTOR]
    pointer = int(clause.rule_source.split("/")[-1])
    assert clause.rule_text == raw["constraint_hard_rules"][pointer]
    assert "segregation of duties" in clause.rule_text


def test_account_forced_human_clause_byte_equal_to_seed():
    raw = _raw()
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    clauses = build_policy_clauses(spec)
    clause = clauses[PolicyReason.ACCOUNT_FORCED_HUMAN]
    pointer = int(clause.rule_source.split("/")[-1])
    assert clause.rule_text == raw["constraint_hard_rules"][pointer]
    assert "Customer Funds (Settlement)" in clause.rule_text


def test_override_policy_clauses_byte_equal_to_seed():
    raw = _raw()
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    clauses = build_policy_clauses(spec)
    for reason in (
        PolicyReason.LLM_PROPOSAL_REQUIRES_HUMAN,
        PolicyReason.ENGINE_LLM_DISAGREE_HOLD,
    ):
        clause = clauses[reason]
        assert clause.rule_source == "matching_spec.json#/override_policy"
        assert clause.rule_text == raw["override_policy"]


def test_strategy_clause_uses_strategy_notes_byte_equal():
    raw = _raw()
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    fuzzy = strategy_clause(spec, MatchType.FUZZY)
    multi = strategy_clause(spec, MatchType.MULTI_TO_ONE)

    fuzzy_idx = next(i for i, s in enumerate(raw["strategies"]) if s["name"] == "fuzzy_match")
    multi_idx = next(i for i, s in enumerate(raw["strategies"]) if s["name"] == "multi_to_one")
    assert fuzzy.rule_source == f"matching_spec.json#/strategies/{fuzzy_idx}/notes"
    assert multi.rule_source == f"matching_spec.json#/strategies/{multi_idx}/notes"
    assert fuzzy.rule_text == raw["strategies"][fuzzy_idx]["notes"]
    assert multi.rule_text == raw["strategies"][multi_idx]["notes"]
