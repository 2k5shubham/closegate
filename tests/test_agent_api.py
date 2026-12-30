"""FastAPI tests with the agent loop and mcp_client mocked.

Verifies endpoint shapes, session lifecycle, the approval round-trip
(/chat surfaces an envelope -> /matches/{id}/confirm resolves it as the human
actor), and read-proxy plumbing.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from closegate_agent.agent.loop import ChatResponse, PendingApprovalSummary
from closegate_agent.config import AgentSettings
from closegate_agent.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def app_client(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(Path(__file__).resolve().parent.parent)
    settings = AgentSettings(
        db_path=tmp_path / "agent.db",
        port=8000,
        model="claude-opus-4-7",
        eval_model="claude-sonnet-4-6",
        engine_mcp_url="http://test/mcp",
    )
    app = create_app(settings)
    return TestClient(app)


def test_lifespan_opens_and_closes_mcp_pool(tmp_path: Path, monkeypatch):
    """The lifespan handler inits the MCP pool on startup, closes it on exit."""
    monkeypatch.chdir(Path(__file__).resolve().parent.parent)
    settings = AgentSettings(
        db_path=tmp_path / "agent.db",
        port=8000,
        model="claude-opus-4-7",
        eval_model="claude-sonnet-4-6",
        engine_mcp_url="http://test/mcp",
    )
    init_pool = AsyncMock()
    close_pool = AsyncMock()
    with (
        patch("closegate_agent.main.mcp_client.init_pool", init_pool),
        patch("closegate_agent.main.mcp_client.close_pool", close_pool),
    ):
        with TestClient(create_app(settings)):
            init_pool.assert_awaited_once_with()
            close_pool.assert_not_awaited()
        close_pool.assert_awaited_once_with()


def test_healthz(app_client):
    r = app_client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "mcp_pool" in body
    assert body["mcp_pool"]["alive"] is True


def test_create_session(app_client):
    r = app_client.post("/sessions")
    assert r.status_code == 200
    body = r.json()
    assert body["session_id"].startswith("sess-")
    assert body["llm_actor_id"].startswith("llm:")
    assert body["human_actor_id"].startswith("human:")


def test_chat_returns_response_with_pending_approval(app_client):
    r = app_client.post("/sessions")
    sess = r.json()
    fake = ChatResponse(
        text="I propose match MATCH-1, but it's above the threshold.",
        pending_approvals=[
            PendingApprovalSummary(
                approval_id="appr-1",
                match_id="MATCH-1",
                reason="MATERIALITY_OVER_THRESHOLD",
                envelope={
                    "requires_human_approval": True,
                    "policy_violation": {
                        "reason": "MATERIALITY_OVER_THRESHOLD",
                        "rule_text": "Auto-confirm is NEVER permitted ...",
                        "rule_source": "matching_spec.json#/constraint_hard_rules/0",
                    },
                    "match": {"id": "MATCH-1", "amount_usd": 50000.0},
                },
            )
        ],
        tool_calls=[
            {"tool": "mcp__recon__confirm_match", "input": {"match_id": "MATCH-1"}, "id": "tu-1"}
        ],
        duration_ms=842.0,
        total_cost_usd=0.012,
        raw_messages=[],
    )
    with patch(
        "closegate_agent.main.chat_turn",
        new=AsyncMock(return_value=fake),
    ):
        r = app_client.post(
            "/chat",
            json={
                "session_id": sess["session_id"],
                "message": "propose matches above threshold",
            },
        )
    assert r.status_code == 200
    body = r.json()
    assert "above the threshold" in body["response"]
    assert len(body["pending_approvals"]) == 1
    pa = body["pending_approvals"][0]
    assert pa["match_id"] == "MATCH-1"
    assert pa["reason"] == "MATERIALITY_OVER_THRESHOLD"
    assert (
        pa["envelope"]["policy_violation"]["rule_source"]
        == "matching_spec.json#/constraint_hard_rules/0"
    )


def test_human_confirm_calls_engine_with_human_actor(app_client):
    r = app_client.post("/sessions")
    sess = r.json()
    captured: dict = {}

    async def fake_call_tool(url, tool_name, args, actor_id):
        captured["url"] = url
        captured["tool_name"] = tool_name
        captured["args"] = args
        captured["actor_id"] = actor_id
        return {"state": "CONFIRMED", "match": {"id": args["match_id"]}}

    with patch("closegate_agent.main.mcp_client.call_tool", new=fake_call_tool):
        r = app_client.post(
            "/matches/MATCH-1/confirm",
            json={"session_id": sess["session_id"], "rationale": "month-end ok"},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "CONFIRMED"
    # The boundary discipline: confirm goes to engine MCP as the HUMAN actor
    # bound to this session, never the LLM actor.
    assert captured["actor_id"] == sess["human_actor_id"]
    assert captured["actor_id"].startswith("human:")
    assert captured["tool_name"] == "confirm_match"
    assert captured["args"] == {"match_id": "MATCH-1", "rationale": "month-end ok"}


def test_human_confirm_resolves_pending_approval(app_client):
    """When a session has a PENDING approval for the match being confirmed,
    the approval row is marked RESOLVED + the action recorded."""
    r = app_client.post("/sessions")
    sess = r.json()

    # Seed a pending approval in agent.db.
    from closegate_agent.store import db as agent_db
    from closegate_agent.store.repos import PendingApprovalRepo

    settings = app_client.app.state.settings
    cx = agent_db.connect(settings.db_path)
    try:
        with agent_db.tx(cx):
            PendingApprovalRepo.create(
                cx,
                "appr-XYZ",
                sess["session_id"],
                "MATCH-PENDING",
                "MATERIALITY_OVER_THRESHOLD",
                {"match": {"id": "MATCH-PENDING"}},
            )
    finally:
        cx.close()

    async def fake_call_tool(url, tool_name, args, actor_id):
        return {"state": "CONFIRMED", "match": {"id": args["match_id"]}}

    with patch("closegate_agent.main.mcp_client.call_tool", new=fake_call_tool):
        r = app_client.post(
            "/matches/MATCH-PENDING/confirm",
            json={"session_id": sess["session_id"], "rationale": "ok"},
        )
    assert r.status_code == 200

    # Verify the pending approval is now resolved.
    cx = agent_db.connect(settings.db_path)
    try:
        pending = PendingApprovalRepo.list_pending(cx, sess["session_id"])
        assert pending == [], "approval should be resolved"
        row = cx.execute(
            "SELECT state, resolved_action, rationale FROM pending_approvals WHERE id=?",
            ("appr-XYZ",),
        ).fetchone()
        assert row["state"] == "RESOLVED"
        assert row["resolved_action"] == "approved"
        assert row["rationale"] == "ok"
    finally:
        cx.close()


def test_read_proxy_calls_mcp_resource(app_client):
    captured: dict = {}

    async def fake_read_resource(url, uri, actor_id):
        captured["uri"] = uri
        captured["actor_id"] = actor_id
        return {"entries_by_state": {"CONFIRMED": 1}}

    with patch(
        "closegate_agent.main.mcp_client.read_resource",
        new=fake_read_resource,
    ):
        r = app_client.get("/status")
    assert r.status_code == 200
    assert captured["uri"] == "recon://status"
    assert captured["actor_id"].startswith("human:")
    assert r.json() == {"entries_by_state": {"CONFIRMED": 1}}


def test_chat_unknown_session_404(app_client):
    r = app_client.post(
        "/chat",
        json={
            "session_id": "sess-bogus",
            "message": "hi",
        },
    )
    assert r.status_code == 404


def test_session_traces_endpoint(app_client):
    r = app_client.post("/sessions")
    sess = r.json()
    # No traces yet
    r = app_client.get(f"/sessions/{sess['session_id']}/traces")
    assert r.status_code == 200
    assert r.json() == {"items": []}


def test_matches_endpoint_follows_resource_pagination(app_client):
    """/matches/{state} returns every page so the list agrees with the KPI count."""
    pages = {
        "recon://matches/PROPOSED_MATCH": {
            "state": "PROPOSED_MATCH",
            "total": 3,
            "limit": 2,
            "next_offset": 2,
            "items": [{"id": "m1"}, {"id": "m2"}],
        },
        "recon://matches/PROPOSED_MATCH/2": {
            "state": "PROPOSED_MATCH",
            "total": 3,
            "offset": 2,
            "limit": 2,
            "next_offset": None,
            "items": [{"id": "m3"}],
        },
    }

    async def fake_read(_url, uri, _actor):
        return pages[uri]

    with patch("closegate_agent.main.mcp_client.read_resource", side_effect=fake_read):
        r = app_client.get("/matches/PROPOSED_MATCH")
    assert r.status_code == 200
    body = r.json()
    assert [m["id"] for m in body["items"]] == ["m1", "m2", "m3"]
    assert body["total"] == 3 and body["next_offset"] is None
