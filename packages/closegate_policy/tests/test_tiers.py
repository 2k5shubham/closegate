"""Tier enum + register_tool decorator + lookup."""

from __future__ import annotations

import pytest

from closegate_policy.tiers import (
    Tier,
    ToolInfo,
    get_tool_info,
    list_registered_tools,
    register_tool,
    reset_registry_for_tests,
)


@pytest.fixture(autouse=True)
def _reset_registry():
    """Each test starts with a clean tool registry."""
    reset_registry_for_tests()
    yield
    reset_registry_for_tests()


# --- Tier --------------------------------------------------------------------


def test_tier_string_values_are_yaml_safe():
    # Tier values must be plain strings so they round-trip through YAML/JSON.
    for t in Tier:
        assert isinstance(t.value, str)
        assert t.value == t.name


def test_tier_descriptions():
    assert Tier.T0.description == "read-only / propose"
    assert Tier.T3.description == "irreversible / systemic"


def test_requires_human_predicates():
    assert Tier.T0.requires_human is False
    assert Tier.T1.requires_human is False
    assert Tier.T2.requires_human is True
    assert Tier.T3.requires_human is True


def test_requires_dual_approval_predicate():
    assert Tier.T0.requires_dual_approval is False
    assert Tier.T1.requires_dual_approval is False
    assert Tier.T2.requires_dual_approval is False
    assert Tier.T3.requires_dual_approval is True


# --- register_tool decorator -------------------------------------------------


def test_register_tool_records_metadata():
    @register_tool(tier=Tier.T1, idempotency_scope="(match_id, version)")
    def reject_match(match_id: str, version: int):
        """Reject a proposed match."""

    info = get_tool_info("reject_match")
    assert info.name == "reject_match"
    assert info.tier is Tier.T1
    assert info.idempotency_scope == "(match_id, version)"
    assert info.description == "Reject a proposed match."


def test_register_tool_decorator_returns_function_unchanged():
    @register_tool(tier=Tier.T0)
    def propose(*, gl_id: str):
        return ("proposed", gl_id)

    # Function still callable with original behavior.
    assert propose(gl_id="GL-1") == ("proposed", "GL-1")


def test_register_tool_idempotent_on_identical_metadata():
    @register_tool(tier=Tier.T1)
    def fn():
        """X."""

    # Re-registering with same fields is allowed (e.g. module reload).
    @register_tool(tier=Tier.T1)
    def fn():  # noqa: F811
        """X."""


def test_register_tool_conflict_raises():
    @register_tool(tier=Tier.T1)
    def conflicting():
        """A."""

    with pytest.raises(ValueError, match="already registered"):
        @register_tool(tier=Tier.T2)  # different tier
        def conflicting():  # noqa: F811
            """A."""


def test_get_tool_info_unknown_raises():
    with pytest.raises(KeyError, match="not registered"):
        get_tool_info("nonexistent_tool")


def test_list_registered_tools_sorted():
    @register_tool(tier=Tier.T0)
    def zulu():
        """Z."""

    @register_tool(tier=Tier.T0)
    def alpha():
        """A."""

    out = list_registered_tools()
    assert [t.name for t in out] == ["alpha", "zulu"]
