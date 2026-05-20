"""Match FSM — state graph correctness and transition routing."""

from __future__ import annotations

import pytest

from closegate_policy.fsm.base import (
    InvariantViolation,
    TransitionError,
    reachable_states,
)
from closegate_policy.fsm.match import (
    CONFIRMED,
    EXCEPTION,
    MATCH_FSM,
    PROPOSED,
    REJECTED,
    UNMATCHED,
)
from closegate_policy.tiers import Tier


def test_match_fsm_terminal_states():
    assert MATCH_FSM.is_terminal(CONFIRMED)
    assert MATCH_FSM.is_terminal(REJECTED)
    assert not MATCH_FSM.is_terminal(UNMATCHED)
    assert not MATCH_FSM.is_terminal(PROPOSED)
    assert not MATCH_FSM.is_terminal(EXCEPTION)


def test_match_fsm_no_terminal_to_terminal():
    """Spot-check: confirm + reject are terminal and have no outgoing transitions."""
    assert MATCH_FSM.transitions_from(CONFIRMED) == []
    assert MATCH_FSM.transitions_from(REJECTED) == []


def test_match_fsm_all_states_reachable_from_unmatched():
    reachable = reachable_states(MATCH_FSM, initial=[UNMATCHED])
    assert reachable == {UNMATCHED, PROPOSED, EXCEPTION, CONFIRMED, REJECTED}


def test_propose_is_t0():
    t = MATCH_FSM.find(UNMATCHED, "propose")
    assert t.tier is Tier.T0
    assert t.to_state == PROPOSED


def test_confirm_is_t2_with_distinct_actor():
    t = MATCH_FSM.find(PROPOSED, "confirm")
    assert t.tier is Tier.T2
    assert t.requires_distinct_actor is True


def test_reject_is_t1():
    t = MATCH_FSM.find(PROPOSED, "reject")
    assert t.tier is Tier.T1


def test_resolve_dual_is_t3_requires_distinct_human():
    t = MATCH_FSM.find(EXCEPTION, "resolve_dual")
    assert t.tier is Tier.T3
    assert t.requires_distinct_human is True


def test_confirm_sod_enforced_at_runtime():
    """The proposer cannot confirm their own match."""
    with pytest.raises(TransitionError, match="SoD"):
        MATCH_FSM.transition(
            from_state=PROPOSED,
            name="confirm",
            actor_id="engine:v1",
            previous_actor_id="engine:v1",
        )
    # Different actor — allowed.
    t = MATCH_FSM.transition(
        from_state=PROPOSED,
        name="confirm",
        actor_id="human:alice",
        previous_actor_id="engine:v1",
    )
    assert t.to_state == CONFIRMED


def test_resolve_dual_requires_distinct_humans():
    with pytest.raises(TransitionError):
        MATCH_FSM.transition(
            from_state=EXCEPTION,
            name="resolve_dual",
            actor_id="human:alice",
            actor_kind="human",
            previous_actor_id="human:alice",
        )
    # LLM cannot fire a T3 dual-human transition either.
    with pytest.raises(TransitionError, match="requires a human"):
        MATCH_FSM.transition(
            from_state=EXCEPTION,
            name="resolve_dual",
            actor_id="llm:session-1",
            actor_kind="llm",
            previous_actor_id="human:alice",
        )
    # Two distinct humans — allowed.
    t = MATCH_FSM.transition(
        from_state=EXCEPTION,
        name="resolve_dual",
        actor_id="human:bob",
        actor_kind="human",
        previous_actor_id="human:alice",
    )
    assert t.to_state == CONFIRMED


def test_unknown_transition_lists_available():
    with pytest.raises(TransitionError, match="available:"):
        MATCH_FSM.find(PROPOSED, "delete_forever")
