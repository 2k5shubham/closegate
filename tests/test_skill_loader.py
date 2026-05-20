"""Skill loader: placeholder substitution + drift fail-loud."""

from __future__ import annotations

from pathlib import Path

import pytest

from closegate_agent.agent.system_prompt import render_system_prompt
from closegate_engine.config import load_matching_spec

SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


def test_render_includes_verbatim_override_policy():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    prompt = render_system_prompt(spec)
    assert spec.override_policy in prompt


def test_render_includes_each_constraint_hard_rule_verbatim():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    prompt = render_system_prompt(spec)
    for rule in spec.constraint_hard_rules:
        assert rule in prompt, f"Skill prompt missing rule: {rule!r}"


def test_render_no_unresolved_placeholders():
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    prompt = render_system_prompt(spec)
    assert "{INJECTED_AT_LOAD" not in prompt


def test_render_fails_on_missing_field(tmp_path: Path):
    """Skill referencing a field MatchingSpec doesn't have must fail loudly."""
    skill = tmp_path / "broken.md"
    skill.write_text("# header\n{INJECTED_AT_LOAD: spec.does_not_exist}")
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    with pytest.raises(ValueError, match="does_not_exist"):
        render_system_prompt(spec, skill_file=skill)


def test_render_lists_include_source_pointers():
    """When a list field is rendered each item carries a JSON-pointer source."""
    spec = load_matching_spec(SEED_DIR / "matching_spec.json")
    prompt = render_system_prompt(spec)
    assert "matching_spec.json#/constraint_hard_rules/0" in prompt
    assert "matching_spec.json#/constraint_hard_rules/1" in prompt
    assert "matching_spec.json#/constraint_hard_rules/2" in prompt
    assert "matching_spec.json#/constraint_hard_rules/3" in prompt
