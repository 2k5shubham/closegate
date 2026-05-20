"""agent.db repo CRUD."""

from __future__ import annotations

from pathlib import Path

import pytest

from closegate_agent.store import db as agent_db
from closegate_agent.store.repos import (
    ChatRepo,
    PendingApprovalRepo,
    SessionRepo,
    TraceRepo,
)


@pytest.fixture
def cx(tmp_path: Path):
    db = tmp_path / "agent.db"
    cx_ = agent_db.connect(db)
    agent_db.apply_schema(cx_)
    yield cx_
    cx_.close()


def test_session_create_and_get(cx):
    SessionRepo.create(cx, "sess-1", "human:demo", "llm:sess-1", "claude-opus-4-7")
    s = SessionRepo.get(cx, "sess-1")
    assert s["id"] == "sess-1"
    assert s["human_actor_id"] == "human:demo"
    assert s["llm_actor_id"] == "llm:sess-1"


def test_chat_messages_round_trip(cx):
    SessionRepo.create(cx, "sess-1", "human:demo", "llm:sess-1", "m")
    ChatRepo.append(cx, "sess-1", "user", {"text": "hello"})
    ChatRepo.append(cx, "sess-1", "assistant", {"text": "hi back"})
    msgs = ChatRepo.for_session(cx, "sess-1")
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"]["text"] == "hello"
    assert msgs[1]["role"] == "assistant"


def test_trace_record_and_summary(cx):
    SessionRepo.create(cx, "sess-1", "human:demo", "llm:sess-1", "m")
    TraceRepo.record(cx, "sess-1", 1, "agent_turn", latency_ms=42.5,
                     input_tokens=100, output_tokens=50)
    TraceRepo.record(cx, "sess-1", 1, "mcp_tool_call", latency_ms=12.0,
                     tool_name="confirm_match")
    rows = TraceRepo.for_session(cx, "sess-1")
    assert len(rows) == 2
    summary = TraceRepo.latency_summary(cx)
    by_kind = {(r["kind"], r["tool_name"]): r for r in summary}
    assert by_kind[("agent_turn", None)]["n"] == 1
    assert by_kind[("mcp_tool_call", "confirm_match")]["n"] == 1


def test_pending_approval_lifecycle(cx):
    SessionRepo.create(cx, "sess-1", "human:demo", "llm:sess-1", "m")
    envelope = {
        "match": {"id": "MATCH-1"},
        "policy_violation": {"reason": "MATERIALITY_OVER_THRESHOLD"},
    }
    PendingApprovalRepo.create(cx, "appr-1", "sess-1", "MATCH-1",
                               "MATERIALITY_OVER_THRESHOLD", envelope)
    pending = PendingApprovalRepo.list_pending(cx, "sess-1")
    assert len(pending) == 1
    assert pending[0]["envelope"]["match"]["id"] == "MATCH-1"

    PendingApprovalRepo.resolve(cx, "appr-1", "approved", "ok")
    after = PendingApprovalRepo.list_pending(cx, "sess-1")
    assert after == []

    fetch = PendingApprovalRepo.get_by_match(cx, "MATCH-1", "sess-1")
    assert fetch is None  # no longer pending


def test_get_by_match_returns_most_recent_pending(cx):
    SessionRepo.create(cx, "sess-1", "human:demo", "llm:sess-1", "m")
    PendingApprovalRepo.create(cx, "a1", "sess-1", "M", "X", {"match": {"id": "M"}})
    PendingApprovalRepo.create(cx, "a2", "sess-1", "M", "X", {"match": {"id": "M"}})
    fetched = PendingApprovalRepo.get_by_match(cx, "M", "sess-1")
    assert fetched["id"] == "a2"  # most recent
