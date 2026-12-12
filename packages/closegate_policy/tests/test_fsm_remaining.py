"""Smoke tests for the remaining 4 FSMs (agent_session, ingestion_job,
exception, period_close) — construction validity + key tier assignments."""

from __future__ import annotations

import pytest
from closegate_policy.fsm.agent_session import (
    ABORTED,
    AGENT_SESSION_FSM,
    AWAITING_APPROVAL,
    COMPLETED,
    IN_TURN,
    STARTED,
    TIMED_OUT,
)
from closegate_policy.fsm.base import TransitionError, reachable_states
from closegate_policy.fsm.exception import (
    ASSIGNED,
    DETECTED,
    DISMISSED,
    ESCALATED,
    EXCEPTION_FSM,
    INVESTIGATING,
    RESOLVED,
)
from closegate_policy.fsm.ingestion_job import COMPLETED as JOB_COMPLETED
from closegate_policy.fsm.ingestion_job import FAILED as JOB_FAILED
from closegate_policy.fsm.ingestion_job import (
    INGESTION_JOB_FSM,
    SCHEDULED,
)
from closegate_policy.fsm.ingestion_job import PARTIAL as JOB_PARTIAL
from closegate_policy.fsm.period_close import (
    CLOSED,
    CLOSING,
    OPEN,
    PERIOD_CLOSE_FSM,
)
from closegate_policy.tiers import Tier

# --- agent_session ------------------------------------------------------------


def test_agent_session_terminal_states():
    for s in (COMPLETED, TIMED_OUT, ABORTED):
        assert AGENT_SESSION_FSM.is_terminal(s)


def test_agent_session_reachability():
    assert reachable_states(AGENT_SESSION_FSM, initial=[STARTED]) == {
        STARTED,
        IN_TURN,
        AWAITING_APPROVAL,
        COMPLETED,
        TIMED_OUT,
        ABORTED,
    }


def test_agent_session_surface_then_resume_loop():
    """After surfacing approval, system can resume back to IN_TURN."""
    AGENT_SESSION_FSM.transition(
        from_state=IN_TURN,
        name="surface_approval",
        actor_id="closegate:engine",
        is_system=True,
    )
    AGENT_SESSION_FSM.transition(
        from_state=AWAITING_APPROVAL,
        name="resume",
        actor_id="closegate:engine",
        is_system=True,
    )


def test_agent_session_abort_is_t1_user():
    t = AGENT_SESSION_FSM.find(IN_TURN, "abort")
    assert t.tier is Tier.T1
    assert t.system_only is False


# --- ingestion_job -----------------------------------------------------------


def test_ingestion_job_terminal_states():
    for s in (JOB_COMPLETED, JOB_FAILED, JOB_PARTIAL):
        assert INGESTION_JOB_FSM.is_terminal(s)


def test_ingestion_job_happy_path_reachable():
    # SCHEDULED → FETCHING → VALIDATING → IMPORTING → COMPLETED
    reachable = reachable_states(INGESTION_JOB_FSM, initial=[SCHEDULED])
    assert JOB_COMPLETED in reachable
    assert JOB_FAILED in reachable
    assert JOB_PARTIAL in reachable


def test_ingestion_job_all_failures_are_system_only():
    """All FAILED-bound transitions must be system_only."""
    failure_transitions = [t for t in INGESTION_JOB_FSM.transitions if t.to_state == JOB_FAILED]
    assert failure_transitions, "must declare at least one FAILED transition"
    for t in failure_transitions:
        assert t.system_only, f"{t.name}: failure transitions must be system_only"


def test_ingestion_job_start_blocked_for_humans():
    with pytest.raises(TransitionError, match="system_only"):
        INGESTION_JOB_FSM.transition(from_state=SCHEDULED, name="start", actor_id="human:alice")


# --- exception lifecycle -----------------------------------------------------


def test_exception_terminal_states():
    assert EXCEPTION_FSM.is_terminal(RESOLVED)
    assert EXCEPTION_FSM.is_terminal(DISMISSED)
    # ESCALATED is not terminal — manager has to act.
    assert not EXCEPTION_FSM.is_terminal(ESCALATED)


def test_exception_full_reachability():
    assert reachable_states(EXCEPTION_FSM, initial=[DETECTED]) == {
        DETECTED,
        ASSIGNED,
        INVESTIGATING,
        ESCALATED,
        RESOLVED,
        DISMISSED,
    }


def test_exception_resolve_requires_sod():
    with pytest.raises(TransitionError, match="SoD"):
        EXCEPTION_FSM.transition(
            from_state=INVESTIGATING,
            name="resolve",
            actor_id="human:alice",
            previous_actor_id="human:alice",
        )


def test_exception_manager_resolve_requires_distinct_human():
    # LLM cannot manager-resolve.
    with pytest.raises(TransitionError, match="requires a human"):
        EXCEPTION_FSM.transition(
            from_state=ESCALATED,
            name="manager_resolve",
            actor_id="llm:1",
            actor_kind="llm",
            previous_actor_id="human:alice",
        )


# --- period_close ------------------------------------------------------------


def test_period_close_no_terminal_states():
    """Closed periods are reopenable; the FSM has no terminal states."""
    assert PERIOD_CLOSE_FSM.terminal == frozenset()


def test_period_close_reopen_is_t3_distinct_human():
    t = PERIOD_CLOSE_FSM.find(CLOSED, "reopen")
    assert t.tier is Tier.T3
    assert t.requires_distinct_human is True


def test_period_close_finalize_requires_sod():
    with pytest.raises(TransitionError, match="SoD"):
        PERIOD_CLOSE_FSM.transition(
            from_state=CLOSING,
            name="finalize",
            actor_id="human:alice",
            previous_actor_id="human:alice",
        )


def test_period_close_reopen_blocked_for_llm():
    with pytest.raises(TransitionError, match="requires a human"):
        PERIOD_CLOSE_FSM.transition(
            from_state=CLOSED,
            name="reopen",
            actor_id="llm:1",
            actor_kind="llm",
            previous_actor_id="human:alice",
        )


def test_period_close_full_cycle():
    """OPEN → CLOSING → CLOSED → OPEN (reopen) round-trip."""
    PERIOD_CLOSE_FSM.transition(from_state=OPEN, name="begin_close", actor_id="human:alice")
    PERIOD_CLOSE_FSM.transition(
        from_state=CLOSING, name="finalize", actor_id="human:bob", previous_actor_id="human:alice"
    )
    PERIOD_CLOSE_FSM.transition(
        from_state=CLOSED,
        name="reopen",
        actor_id="human:carol",
        actor_kind="human",
        previous_actor_id="human:bob",
    )
