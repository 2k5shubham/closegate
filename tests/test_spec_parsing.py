"""Spec parsing — derived fields match what's actually written in matching_spec.json.

Round-trip protection: if matching_spec.json drifts in shape, parsing fails;
if it drifts in values, this test catches the discrepancy.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from closegate_engine.config import load_matching_spec

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


def test_materiality_threshold_matches_seed():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    # Materiality is Decimal end-to-end; compare against canonical Decimal value.
    assert spec.materiality_threshold_usd == Decimal(10000)


def test_always_human_accounts_extracted():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.always_human_accounts == ["1030"]


def test_fuzzy_tolerances_extracted():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.fuzzy_amount_tolerance_usd == Decimal(5)
    # 0.1% expressed as fraction: parsed via Decimal(0.1)/Decimal(100) = 0.001.
    assert spec.fuzzy_amount_tolerance_pct == Decimal("0.001")


def test_multi_sum_tolerance_extracted():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.multi_sum_tolerance_usd == Decimal(1)


def test_aged_exception_days_extracted():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.aged_exception_business_days == 5


def test_strategies_preserved_verbatim():
    raw = json.loads((SEED_DIR / "matching_spec.json").read_text())
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    for original, parsed in zip(raw["strategies"], spec.strategies, strict=True):
        assert parsed.name == original["name"]
        assert parsed.description == original["description"]
        assert parsed.auto_confirm == original["auto_confirm"]


def test_constraint_hard_rules_preserved_verbatim():
    raw = json.loads((SEED_DIR / "matching_spec.json").read_text())
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.constraint_hard_rules == raw["constraint_hard_rules"]


def test_override_policy_preserved_verbatim():
    raw = json.loads((SEED_DIR / "matching_spec.json").read_text())
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    assert spec.override_policy == raw["override_policy"]
