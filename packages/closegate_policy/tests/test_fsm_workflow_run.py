"""WorkflowRun FSM — start, complete, fail, cancel, timeout."""

from __future__ import annotations

import pytest
from closegate_policy.fsm.base import TransitionError, reachable_states
from closegate_policy.fsm.workflow_run import (
    CANCELLED,
    FAILED,
    INITIATED,
    RUNNING,
    SUCCESS,
    TIMED_OUT,
    WORKFLOW_RUN_FSM,
)
from closegate_policy.tiers import Tier


def test_terminal_states():
    for s in (SUCCESS, FAILED, CANCELLED, TIMED_OUT):
        assert WORKFLOW_RUN_FSM.is_terminal(s)
    assert not WORKFLOW_RUN_FSM.is_terminal(INITIATED)
    assert not WORKFLOW_RUN_FSM.is_terminal(RUNNING)


def test_all_states_reachable_from_initiated():
    assert reachable_states(WORKFLOW_RUN_FSM, initial=[INITIATED]) == {
        INITIATED,
        RUNNING,
        SUCCESS,
        FAILED,
        CANCELLED,
        TIMED_OUT,
    }


def test_start_is_system_only():
    t = WORKFLOW_RUN_FSM.find(INITIATED, "start")
    assert t.system_only is True
    assert t.tier is Tier.T0


def test_cancel_is_t1():
    t = WORKFLOW_RUN_FSM.find(RUNNING, "cancel")
    assert t.tier is Tier.T1
    assert t.system_only is False


def test_timeout_has_default_timeout_seconds():
    t = WORKFLOW_RUN_FSM.find(RUNNING, "timeout")
    assert t.timeout_seconds is not None
    assert t.timeout_seconds >= 60  # at least one minute


def test_start_blocked_for_human():
    with pytest.raises(TransitionError, match="system_only"):
        WORKFLOW_RUN_FSM.transition(from_state=INITIATED, name="start", actor_id="human:alice")


def test_human_cancel_allowed():
    t = WORKFLOW_RUN_FSM.transition(from_state=RUNNING, name="cancel", actor_id="human:alice")
    assert t.to_state == CANCELLED
