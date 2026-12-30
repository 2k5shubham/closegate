"""closegate_policy.identity — Actor primitives + prefix derivation + SoD."""

from __future__ import annotations

import pytest
from closegate_policy.identity import (
    Actor,
    ActorKind,
    actor_from_id,
    derive_actor_kind,
    violates_dual_human,
    violates_sod,
)

# --- ActorKind enum ---------------------------------------------------------


def test_actor_kind_string_values():
    assert ActorKind.HUMAN.value == "human"
    assert ActorKind.ENGINE.value == "engine"
    assert ActorKind.LLM.value == "llm"
    assert ActorKind.SERVICE.value == "service"


# --- Actor model ------------------------------------------------------------


def test_actor_is_human_predicate():
    assert Actor(id="human:alice", kind=ActorKind.HUMAN, display_name="Alice").is_human
    assert not Actor(id="engine:v1", kind=ActorKind.ENGINE, display_name="v1").is_human


def test_actor_is_engine_predicate():
    assert Actor(id="engine:v1", kind=ActorKind.ENGINE, display_name="v1").is_engine


def test_actor_is_llm_predicate():
    assert Actor(id="llm:s1", kind=ActorKind.LLM, display_name="LLM s1").is_llm


def test_actor_is_service_predicate():
    actor = Actor(id="service:voicegate-api", kind=ActorKind.SERVICE, display_name="voicegate")
    assert actor.is_service
    assert not actor.is_human


# --- derive_actor_kind ------------------------------------------------------


@pytest.mark.parametrize(
    "actor_id,expected_kind",
    [
        ("human:alice", ActorKind.HUMAN),
        ("human:alice@yourcompany.com", ActorKind.HUMAN),
        ("human:emp-12345", ActorKind.HUMAN),
        ("llm:01HXY12345", ActorKind.LLM),
        ("llm:claude-session", ActorKind.LLM),
        ("engine:v1", ActorKind.ENGINE),
        ("engine:auto-confirm", ActorKind.ENGINE),
        ("engine:sweeper", ActorKind.ENGINE),
        ("service:voicegate-api", ActorKind.SERVICE),
    ],
)
def test_derive_actor_kind_recognised_prefixes(actor_id, expected_kind):
    assert derive_actor_kind(actor_id) == expected_kind


@pytest.mark.parametrize(
    "actor_id",
    [
        "alice",  # no prefix
        "user:alice",  # unknown prefix
        "system:closegate",  # unknown prefix
        "HUMAN:alice",  # case-sensitive — must be lowercase
        "",  # empty
    ],
)
def test_derive_actor_kind_unknown_prefix_raises(actor_id):
    with pytest.raises(ValueError, match="no known kind prefix"):
        derive_actor_kind(actor_id)


# --- actor_from_id ----------------------------------------------------------


def test_actor_from_id_basic():
    a = actor_from_id("human:alice")
    assert a.id == "human:alice"
    assert a.kind == ActorKind.HUMAN
    assert a.display_name == "human:alice"


def test_actor_from_id_with_display_name():
    a = actor_from_id("llm:s1", display_name="Claude session 1")
    assert a.id == "llm:s1"
    assert a.kind == ActorKind.LLM
    assert a.display_name == "Claude session 1"


def test_actor_from_id_unknown_prefix_raises():
    with pytest.raises(ValueError):
        actor_from_id("unknown:foo")


# --- violates_sod -----------------------------------------------------------


def test_sod_same_actor_violates():
    assert violates_sod(proposer_id="engine:v1", confirmer_id="engine:v1") is True


def test_sod_different_actors_passes():
    assert violates_sod(proposer_id="engine:v1", confirmer_id="human:alice") is False


def test_sod_is_symmetric():
    a = violates_sod(proposer_id="engine:v1", confirmer_id="human:alice")
    b = violates_sod(proposer_id="human:alice", confirmer_id="engine:v1")
    assert a == b


def test_sod_two_humans_distinct_passes():
    assert violates_sod(proposer_id="human:alice", confirmer_id="human:bob") is False


# --- violates_dual_human ----------------------------------------------------


def test_dual_human_two_distinct_humans_passes():
    assert (
        violates_dual_human(
            first_actor_id="human:alice",
            first_actor_kind=ActorKind.HUMAN,
            second_actor_id="human:bob",
            second_actor_kind=ActorKind.HUMAN,
        )
        is False
    )


def test_dual_human_same_person_violates():
    assert (
        violates_dual_human(
            first_actor_id="human:alice",
            first_actor_kind=ActorKind.HUMAN,
            second_actor_id="human:alice",
            second_actor_kind=ActorKind.HUMAN,
        )
        is True
    )


def test_dual_human_llm_actor_violates():
    """LLM actors are structurally excluded from T3 dual-human transitions."""
    assert (
        violates_dual_human(
            first_actor_id="human:alice",
            first_actor_kind=ActorKind.HUMAN,
            second_actor_id="llm:s1",
            second_actor_kind=ActorKind.LLM,
        )
        is True
    )


def test_dual_human_engine_actor_violates():
    """Engine actors are also excluded — only humans count."""
    assert (
        violates_dual_human(
            first_actor_id="human:alice",
            first_actor_kind=ActorKind.HUMAN,
            second_actor_id="engine:v1",
            second_actor_kind=ActorKind.ENGINE,
        )
        is True
    )


def test_dual_human_accepts_string_kinds():
    """The function accepts ActorKind enums or raw strings ("human", "llm")."""
    assert (
        violates_dual_human(
            first_actor_id="human:alice",
            first_actor_kind="human",
            second_actor_id="human:bob",
            second_actor_kind="human",
        )
        is False
    )
