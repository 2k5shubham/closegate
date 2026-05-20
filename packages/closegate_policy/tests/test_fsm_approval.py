"""Approval envelope FSM — submit, approve, reject, withdraw, expire."""

from __future__ import annotations

import pytest

from closegate_policy.fsm.approval import (
    APPROVAL_FSM,
    APPROVED,
    CREATED,
    EXPIRED,
    PENDING,
    REJECTED,
    WITHDRAWN,
)
from closegate_policy.fsm.base import TransitionError, reachable_states
from closegate_policy.tiers import Tier


def test_terminal_states():
    for s in (APPROVED, REJECTED, WITHDRAWN, EXPIRED):
        assert APPROVAL_FSM.is_terminal(s)
    assert not APPROVAL_FSM.is_terminal(CREATED)
    assert not APPROVAL_FSM.is_terminal(PENDING)


def test_all_states_reachable_from_created():
    reachable = reachable_states(APPROVAL_FSM, initial=[CREATED])
    assert reachable == {CREATED, PENDING, APPROVED, REJECTED, WITHDRAWN, EXPIRED}


def test_submit_is_t0():
    t = APPROVAL_FSM.find(CREATED, "submit")
    assert t.tier is Tier.T0
    assert t.to_state == PENDING


def test_approve_is_t2_distinct_human():
    t = APPROVAL_FSM.find(PENDING, "approve")
    assert t.tier is Tier.T2
    assert t.requires_distinct_human is True


def test_withdraw_only_originator():
    t = APPROVAL_FSM.find(PENDING, "withdraw")
    assert t.only_originator is True


def test_expire_system_only_with_timeout():
    t = APPROVAL_FSM.find(PENDING, "expire")
    assert t.system_only is True
    assert t.timeout_seconds is not None
    assert t.timeout_seconds > 0


def test_approve_requires_distinct_human_at_runtime():
    # Same human twice — rejected. SoD check fires first because both flags
    # apply; the resulting error mentions "SoD" rather than "distinct human".
    with pytest.raises(TransitionError, match="SoD"):
        APPROVAL_FSM.transition(
            from_state=PENDING,
            name="approve",
            actor_id="human:alice",
            actor_kind="human",
            previous_actor_id="human:alice",
        )
    # LLM cannot approve.
    with pytest.raises(TransitionError, match="requires a human"):
        APPROVAL_FSM.transition(
            from_state=PENDING,
            name="approve",
            actor_id="llm:1",
            actor_kind="llm",
            previous_actor_id="human:alice",
        )
    # Two distinct humans — allowed.
    t = APPROVAL_FSM.transition(
        from_state=PENDING,
        name="approve",
        actor_id="human:bob",
        actor_kind="human",
        previous_actor_id="human:alice",
    )
    assert t.to_state == APPROVED


def test_withdraw_only_by_originator():
    with pytest.raises(TransitionError, match="only_originator"):
        APPROVAL_FSM.transition(
            from_state=PENDING,
            name="withdraw",
            actor_id="human:bob",
            originator_id="human:alice",
        )
    # Originator can withdraw.
    t = APPROVAL_FSM.transition(
        from_state=PENDING,
        name="withdraw",
        actor_id="human:alice",
        originator_id="human:alice",
    )
    assert t.to_state == WITHDRAWN


def test_expire_blocked_for_non_system_actors():
    with pytest.raises(TransitionError, match="system_only"):
        APPROVAL_FSM.transition(
            from_state=PENDING,
            name="expire",
            actor_id="human:alice",
        )
    # System sweeper allowed.
    t = APPROVAL_FSM.transition(
        from_state=PENDING,
        name="expire",
        actor_id="closegate:sweeper",
        is_system=True,
    )
    assert t.to_state == EXPIRED
