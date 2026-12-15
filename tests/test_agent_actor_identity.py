"""Workspace actions are attributed to the signed-in user (issue #54).

The agent service signs users in and puts the result on
``request.state.actor_id``. These tests check that the identity reaches the
engine's audit log unchanged, that a user cannot act on another user's
session, and that the ``actor_id`` override on ``/mcp/call`` and
``/mcp/read`` is only honoured in ``dev``.

The engine is the real one, in-process: ``mcp_client.call_tool`` and
``read_resource`` are replaced by a bridge that binds the actor the agent
asked for (what ``X-Actor-Id`` does over HTTP) and calls the FastMCP app.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest
from closegate_agent.config import AgentSettings
from closegate_agent.main import create_app
from closegate_engine.config import EngineSettings, MatchingSpec
from closegate_engine.domain.models import MatchState
from closegate_engine.mcp_server import auth
from closegate_engine.mcp_server.server import build_app
from fastapi.testclient import TestClient

from tests.test_ap_agent_actions import _invoice_payload, _seed_ap_baseline
from tests.test_mcp_tools import _call_json, _read_json

ALICE = {"X-Actor-Id": "human:alice"}
BOB = {"X-Actor-Id": "human:bob"}


@pytest.fixture
def env_prod(monkeypatch):
    """Header-trust auth outside dev: no demo-actor fallback."""
    monkeypatch.setenv("CLOSEGATE_ENV", "prod")
    monkeypatch.setenv("CLOSEGATE_AUTH_BACKEND", "header-trust")
    monkeypatch.delenv("CLOSEGATE_AGENT_ENVIRONMENT", raising=False)


@pytest.fixture
def workspace(env_prod, seeded_db: EngineSettings, spec: MatchingSpec, tmp_path: Path, monkeypatch):
    """Agent app wired to an in-process engine over the seeded DB.

    Yields ``(client, engine_service, engine_settings, calls)``; ``calls``
    records the actor id of every engine call the agent made.
    """
    monkeypatch.chdir(Path(__file__).resolve().parent.parent)
    engine_app, service = build_app(settings=seeded_db, spec=spec)

    # The engine proposes matches first, as engine:v1.
    async def _recon():
        auth.set_actor_id("engine:v1")
        await _call_json(engine_app, "run_recon_pass", {})

    asyncio.run(_recon())

    calls: list[tuple[str, str]] = []

    async def bridge_call_tool(_url, tool, args, actor_id):
        calls.append((tool, actor_id))
        token = auth.set_actor_id(actor_id)
        try:
            return await _call_json(engine_app, tool, args)
        finally:
            auth.actor_id_var.reset(token)

    async def bridge_read_resource(_url, uri, actor_id):
        calls.append((uri, actor_id))
        token = auth.set_actor_id(actor_id)
        try:
            return await _read_json(engine_app, uri)
        finally:
            auth.actor_id_var.reset(token)

    settings = AgentSettings(
        db_path=tmp_path / "agent.db",
        engine_mcp_url="http://test/mcp",
    )
    app = create_app(settings)
    with (
        patch("closegate_agent.main.mcp_client.call_tool", new=bridge_call_tool),
        patch("closegate_agent.main.mcp_client.read_resource", new=bridge_read_resource),
    ):
        yield TestClient(app), service, seeded_db, calls


def _audit(settings: EngineSettings) -> list[tuple[str, str, str | None]]:
    cx = sqlite3.connect(settings.db_path)
    try:
        return cx.execute(
            "SELECT actor_id, event_type, match_id FROM audit_events ORDER BY id"
        ).fetchall()
    finally:
        cx.close()


def _session(client: TestClient, who: dict[str, str]) -> str:
    r = client.post("/sessions", headers=who)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["human_actor_id"] == who["X-Actor-Id"]
    return body["session_id"]


def _proposed(service) -> list[str]:
    return [m.id for m in service.list_matches(state=MatchState.PROPOSED_MATCH.value)]


# ---- Sessions take the signed-in actor ----------------------------------------


def test_session_human_actor_is_the_signed_in_user(workspace):
    client, *_ = workspace
    _session(client, ALICE)
    _session(client, BOB)


def test_session_without_identity_is_refused_outside_dev(workspace):
    client, *_ = workspace
    r = client.post("/sessions")
    assert r.status_code == 401


# ---- Audit rows carry each user's own actor id ---------------------------------


def test_two_users_write_audit_rows_under_their_own_ids(workspace):
    client, service, settings, _calls = workspace
    alice_sid = _session(client, ALICE)
    bob_sid = _session(client, BOB)
    m1, m2, m3 = _proposed(service)[:3]

    r = client.post(
        f"/matches/{m1}/confirm",
        json={"session_id": alice_sid, "rationale": "alice reviewed"},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    assert r.json().get("state") == "CONFIRMED", r.json()

    r = client.post(
        f"/matches/{m2}/reject",
        json={"session_id": bob_sid, "rationale": "bob disagrees"},
        headers=BOB,
    )
    assert r.status_code == 200, r.text
    assert "policy_violation" not in r.json(), r.json()

    r = client.post(
        f"/matches/{m3}/escalate",
        json={"session_id": alice_sid, "reason": "needs a controller"},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    assert "error" not in r.json(), r.json()

    rows = _audit(settings)
    by_match = {(match_id, actor) for actor, _evt, match_id in rows}
    assert (m1, "human:alice") in by_match
    assert (m2, "human:bob") in by_match
    assert (m3, "human:alice") in by_match
    assert not any(actor == "human:demo-user" for actor, _e, _m in rows)
    assert not any(actor == "human:test" for actor, _e, _m in rows)


def test_ap_approve_is_attributed_to_the_signed_in_user(workspace):
    """AP approval reaches the engine as the signed-in user.

    The engine's AP tools do not write ``audit_events`` rows yet (#30), so
    this checks the engine call and the approver the engine records.
    """
    client, _service, settings, calls = workspace
    _seed_ap_baseline(settings)
    r = client.post(
        "/mcp/call",
        json={"tool": "ap_ingest_invoice", "args": {"invoice_payload": _invoice_payload()}},
        headers={"X-Actor-Id": "llm:agent"},
    )
    assert r.status_code == 200, r.text

    # The PO was requested by human:alice: she cannot approve it (SoD) ...
    alice_sid = _session(client, ALICE)
    r = client.post(
        "/ap/invoice/INV-001/approve",
        json={"session_id": alice_sid, "rationale": "my own PO"},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    assert r.json()["policy_violation"]["reason"] == "approver_equals_requestor"

    # ... but bob can, and the engine records him as the approver.
    bob_sid = _session(client, BOB)
    calls.clear()
    r = client.post(
        "/ap/invoice/INV-001/approve",
        json={"session_id": bob_sid, "rationale": "three-way match checked"},
        headers=BOB,
    )
    assert r.status_code == 200, r.text
    assert r.json()["approved_by"] == "human:bob"
    assert calls == [("ap_approve_invoice_for_payment", "human:bob")]


# ---- Segregation of duties holds through the workspace --------------------------


def test_alice_cannot_confirm_a_match_she_proposed(workspace):
    client, service, settings, _calls = workspace
    alice_sid = _session(client, ALICE)

    # Alice rejects an engine proposal to free its entries, then re-proposes
    # the same pairing herself, all through the workspace.
    target = service.list_matches(state=MatchState.PROPOSED_MATCH.value)[0]
    r = client.post(
        f"/matches/{target.id}/reject",
        json={"session_id": alice_sid, "rationale": "re-propose by hand"},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/mcp/call",
        json={
            "tool": "propose_match",
            "args": {
                "gl_entry_id": target.gl_entry_id,
                "sl_entry_ids": list(target.sl_entry_ids),
                "match_type": target.match_type.value,
                "rationale": "alice's own proposal",
            },
        },
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    new_id = r.json()["match"]["id"]

    r = client.post(
        f"/matches/{new_id}/confirm",
        json={"session_id": alice_sid, "rationale": "confirming my own proposal"},
        headers=ALICE,
    )
    assert r.status_code == 200, r.text
    pv = r.json()["policy_violation"]
    assert pv["reason"] == "SOD_SAME_ACTOR"
    assert service.get_match(new_id).state == MatchState.PROPOSED_MATCH


# ---- Session ownership -----------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/matches/{m}/confirm", {"rationale": "x"}),
        ("post", "/matches/{m}/reject", {"rationale": "x"}),
        ("post", "/matches/{m}/escalate", {"reason": "x"}),
        ("patch", "/escalations/ESC-1/resolve", {"resolution": "WITHDRAWN"}),
        ("post", "/ap/invoice/INV-001/match", {}),
        ("post", "/ap/invoice/INV-001/approve", {"rationale": "x"}),
        ("post", "/chat", {"message": "hi"}),
        ("post", "/chat/stream", {"message": "hi"}),
    ],
)
def test_cannot_act_on_another_users_session(workspace, method, path, body):
    client, service, _settings, calls = workspace
    alice_sid = _session(client, ALICE)
    m = _proposed(service)[0]
    calls.clear()
    r = getattr(client, method)(
        path.format(m=m), json={"session_id": alice_sid, **body}, headers=BOB
    )
    assert r.status_code == 403, r.text
    assert calls == []


def _pending_approval(client: TestClient, session_id: str, approval_id: str) -> None:
    from closegate_agent.store import db as agent_db
    from closegate_agent.store.repos import PendingApprovalRepo

    cx = agent_db.connect(client.app.state.settings.db_path)
    try:
        with agent_db.tx(cx):
            PendingApprovalRepo.create(
                cx, approval_id, session_id, "MATCH-X", "MATERIALITY_OVER_THRESHOLD", {}
            )
    finally:
        cx.close()


@pytest.mark.parametrize(
    "path",
    [
        "/sessions/{sid}/traces",
        "/sessions/{sid}/messages",
        "/approvals?session_id={sid}",
    ],
)
def test_cannot_read_another_users_session(workspace, path):
    client, *_ = workspace
    alice_sid = _session(client, ALICE)
    _pending_approval(client, alice_sid, "appr-alice")
    r = client.get(path.format(sid=alice_sid), headers=BOB)
    assert r.status_code == 403, r.text
    # The owner still can.
    r = client.get(path.format(sid=alice_sid), headers=ALICE)
    assert r.status_code == 200, r.text


def test_approvals_without_session_lists_only_the_callers_sessions(workspace):
    client, *_ = workspace
    _pending_approval(client, _session(client, ALICE), "appr-alice")
    _pending_approval(client, _session(client, BOB), "appr-bob")
    r = client.get("/approvals", headers=BOB)
    assert r.status_code == 200, r.text
    assert [a["id"] for a in r.json()["items"]] == ["appr-bob"]


def test_approvals_without_session_lists_all_in_dev(workspace, monkeypatch):
    client, *_ = workspace
    _pending_approval(client, _session(client, ALICE), "appr-alice")
    _pending_approval(client, _session(client, BOB), "appr-bob")
    monkeypatch.setenv("CLOSEGATE_ENV", "dev")
    r = client.get("/approvals", headers=BOB)
    assert r.status_code == 200, r.text
    assert {a["id"] for a in r.json()["items"]} == {"appr-alice", "appr-bob"}


# ---- The actor_id override on /mcp/call and /mcp/read ----------------------------


def test_mcp_call_actor_override_refused_outside_dev(workspace):
    client, _service, _settings, calls = workspace
    r = client.post(
        "/mcp/call",
        json={"tool": "run_recon_pass", "args": {}, "actor_id": "engine:v1"},
        headers=ALICE,
    )
    assert r.status_code == 403, r.text
    assert calls == []


def test_mcp_read_actor_override_refused_outside_dev(workspace):
    client, _service, _settings, calls = workspace
    r = client.post(
        "/mcp/read",
        json={"uri": "recon://status", "actor_id": "human:bob"},
        headers=ALICE,
    )
    assert r.status_code == 403, r.text
    assert calls == []


def test_mcp_call_without_override_uses_the_signed_in_actor(workspace):
    client, _service, _settings, calls = workspace
    r = client.post("/mcp/read", json={"uri": "recon://status"}, headers=ALICE)
    assert r.status_code == 200, r.text
    assert calls == [("recon://status", "human:alice")]


def test_mcp_call_actor_override_honoured_in_dev_with_warning(workspace, monkeypatch, caplog):
    client, _service, _settings, calls = workspace
    monkeypatch.setenv("CLOSEGATE_ENV", "dev")
    with caplog.at_level(logging.WARNING, logger="closegate_agent.main"):
        r = client.post(
            "/mcp/read",
            json={"uri": "recon://status", "actor_id": "human:bob"},
            headers=ALICE,
        )
    assert r.status_code == 200, r.text
    assert calls == [("recon://status", "human:bob")]
    assert any("actor_id override" in rec.getMessage() for rec in caplog.records)


# ---- Audit reads are attributable -----------------------------------------------


def test_read_proxies_use_the_signed_in_actor(workspace):
    client, _service, _settings, calls = workspace
    for path in ("/status", "/audit", "/escalations"):
        calls.clear()
        r = client.get(path, headers=BOB)
        assert r.status_code == 200, r.text
        assert calls and all(actor == "human:bob" for _t, actor in calls), (path, calls)
