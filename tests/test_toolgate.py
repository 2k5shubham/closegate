"""Tool-call gate (closegate_engine.toolgate) and its HTTP route, POST /gate/tool-call."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from closegate_engine.config import EngineSettings
from closegate_engine.mcp_server.transport import build_http_app
from closegate_engine.store import db as dbmod
from closegate_engine.toolgate import (
    APPROVAL_TTL,
    ToolCall,
    ToolGate,
    ToolGateClient,
    ToolGateError,
    extract,
    load_map,
)
from closegate_policy.clock import fake_now
from starlette.testclient import TestClient

REPO = Path(__file__).resolve().parent.parent
EXAMPLE_MAP = REPO / "examples/harness-hook/tool-gate.yaml"
PAYLOADS = REPO / "examples/harness-hook/payloads"
AGENT = "llm:claude-code"


def _payload(name: str) -> dict:
    return json.loads((PAYLOADS / f"{name}.json").read_text())


def _call(name: str, actor: str = AGENT) -> ToolCall:
    p = _payload(name)
    return ToolCall(tool_name=p["tool_name"], tool_input=p["tool_input"], actor_id=actor)


@pytest.fixture
def gate(settings: EngineSettings) -> ToolGate:
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g:
        yield g


def _audit(settings: EngineSettings) -> list[dict]:
    cx = dbmod.connect(settings.db_path)
    try:
        rows = cx.execute(
            "SELECT id, actor_id, event_type, payload_json FROM audit_events "
            "WHERE event_type LIKE 'TOOL_CALL_%' ORDER BY id"
        ).fetchall()
        return [dict(r) | {"payload": json.loads(r["payload_json"])} for r in rows]
    finally:
        cx.close()


def test_extract_walks_lists_and_skips_missing():
    data = {"lines": [{"account": "1030"}, {"account": "2010"}, {"other": 1}], "amount": 5}
    assert extract(data, "lines[].account") == ["1030", "2010"]
    assert extract(data, "amount") == [5]
    assert extract(data, "missing.path") == []


def test_example_map_loads():
    gate_map = load_map(EXAMPLE_MAP)
    assert gate_map.rule_for("mcp__ledger__list_accounts").effect == "read"
    assert gate_map.rule_for("mcp__ledger__delete_journal").effect == "deny"
    assert gate_map.rule_for("mcp__bank__wire") is None


def test_bad_map_is_rejected(tmp_path: Path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("tools:\n  mcp__x__y:\n    effect: maybe\n")
    with pytest.raises(ToolGateError):
        load_map(bad)
    bad.write_text("tools:\n  mcp__x__y:\n    effect: write\n    amout: total\n")
    with pytest.raises(ToolGateError, match="unknown keys"):
        load_map(bad)


def test_small_journal_is_allowed_and_audited(gate, settings):
    decision = gate.decide(_call("journal-small"))
    assert decision.decision == "allow"
    rows = _audit(settings)
    assert [r["event_type"] for r in rows] == ["TOOL_CALL_ALLOWED"]
    assert rows[0]["id"] == decision.audit_id
    assert rows[0]["actor_id"] == AGENT
    assert rows[0]["payload"]["tool_name"] == "mcp__ledger__post_journal"


def test_journal_above_materiality_needs_a_human_with_the_verbatim_clause(gate, settings):
    decision = gate.decide(_call("journal-large"))
    assert decision.decision == "requires_human_approval"
    assert decision.reason == "MATERIALITY_OVER_THRESHOLD"
    assert decision.rule_text == (
        "Auto-confirm is NEVER permitted for matches above $10,000, "
        "regardless of match type or confidence."
    )
    assert decision.rule_source == "matching_spec.json#/constraint_hard_rules/0"
    assert "25000" in decision.detail
    assert decision.request_id and decision.request_id.startswith("tcr_")
    assert _audit(settings)[-1]["event_type"] == "TOOL_CALL_APPROVAL_REQUIRED"


def test_always_human_account_needs_a_human(gate):
    decision = gate.decide(_call("payment-customer-funds"))
    assert decision.decision == "requires_human_approval"
    assert decision.reason == "ACCOUNT_FORCED_HUMAN"
    assert "1030" in decision.detail


def test_map_require_approval(gate):
    call = ToolCall(
        tool_name="mcp__ledger__create_payment",
        tool_input={"vendor": "Acme", "amount": 50, "currency": "USD", "from_account": "1010"},
        actor_id=AGENT,
    )
    decision = gate.decide(call)
    assert (decision.decision, decision.reason) == (
        "requires_human_approval",
        "MAP_REQUIRES_APPROVAL",
    )


def test_denied_and_unmapped_tools(gate, settings):
    assert gate.decide(_call("delete-journal")).reason == "MAP_DENIES_TOOL"
    unmapped = gate.decide(ToolCall(tool_name="mcp__bank__wire", tool_input={}, actor_id=AGENT))
    assert (unmapped.decision, unmapped.reason) == ("deny", "UNMAPPED_TOOL")
    assert [r["event_type"] for r in _audit(settings)] == ["TOOL_CALL_DENIED"] * 2


RECORDS_MAP = REPO / "examples/records-hook/tool-gate.yaml"
RECORDS_PAYLOADS = REPO / "examples/records-hook/payloads"


def _records_call(name: str, actor: str) -> ToolCall:
    p = json.loads((RECORDS_PAYLOADS / f"{name}.json").read_text())
    return ToolCall(
        tool_name=p["tool_name"],
        tool_input=p["tool_input"],
        actor_id=actor,
        session_id=p.get("session_id"),
        tool_use_id=p.get("tool_use_id"),
        harness=p.get("harness"),
    )


def test_records_hook_example_map_loads():
    gate_map = load_map(RECORDS_MAP)
    assert gate_map.rule_for("voicegate.read_transcript").effect == "read"
    for action in ("delete_job", "export_bundle", "release_hold"):
        rule = gate_map.rule_for(f"voicegate.{action}")
        assert (rule.effect, rule.require_approval) == ("write", True)
    assert gate_map.rule_for("voicegate.purge_all").effect == "deny"
    assert gate_map.rule_for("other.delete_job") is None


def test_records_hook_service_and_human_requesters(settings):
    """#155: a service asks about its own actions; a human asks for a deletion.

    The held deletion still needs a different human to approve it, so asking
    as a human never approves your own call.
    """
    with ToolGate(settings, load_map(RECORDS_MAP)) as gate:
        read = gate.decide(_records_call("read-transcript", "service:voicegate-api"))
        assert (read.decision, read.reason) == ("allow", "READ_ONLY_TOOL")

        held = gate.decide(_records_call("delete-job", "human:reviewer-1"))
        assert (held.decision, held.reason) == (
            "requires_human_approval",
            "MAP_REQUIRES_APPROVAL",
        )
        assert held.request_id

        export = gate.decide(_records_call("export-bundle", "service:voicegate-api"))
        assert export.decision == "requires_human_approval"

        unknown = gate.decide(_records_call("unknown-action", "service:voicegate-api"))
        assert (unknown.decision, unknown.reason) == ("deny", "MAP_DENIES_TOOL")

        with pytest.raises(ToolGateError, match="cannot"):
            gate.approve(held.request_id, "human:reviewer-1", "my own request")
        with pytest.raises(ToolGateError, match="human"):
            gate.approve(held.request_id, "service:voicegate-api", "the service itself")
        gate.approve(held.request_id, "human:reviewer-2", "Retention expired; hold clear")

        retry = gate.decide(_records_call("delete-job", "human:reviewer-1"))
        assert (retry.decision, retry.reason) == ("allow", "APPROVED_BY_HUMAN")
        assert gate.decide(_records_call("delete-job", "human:reviewer-1")).decision == (
            "requires_human_approval"
        )

    rows = _audit(settings)
    assert [r["event_type"] for r in rows] == [
        "TOOL_CALL_ALLOWED",
        "TOOL_CALL_APPROVAL_REQUIRED",
        "TOOL_CALL_APPROVAL_REQUIRED",
        "TOOL_CALL_DENIED",
        "TOOL_CALL_APPROVED",
        "TOOL_CALL_ALLOWED",
        "TOOL_CALL_APPROVAL_REQUIRED",
    ]
    assert all(
        r["payload"]["harness"] == "voicegate"
        for r in rows
        if r["event_type"] != "TOOL_CALL_APPROVED"
    )
    assert rows[1]["actor_id"] == "human:reviewer-1"
    assert rows[4]["actor_id"] == "human:reviewer-2"


def test_service_actor_cannot_resolve_as_an_mcp_actor(settings, monkeypatch):
    from closegate_engine.mcp_server.auth import resolve_actor

    monkeypatch.setenv("CLOSEGATE_ACTOR_ID", "service:voicegate-api")
    with pytest.raises(ValueError, match="service"):
        resolve_actor(settings)


def test_apply_schema_migrates_actors_to_allow_service_kind(tmp_path):
    """A pre-#155 actors table (kind CHECK without 'service') is rebuilt."""
    cx = dbmod.connect(tmp_path / "old.db")
    try:
        cx.executescript(
            """
            CREATE TABLE actors (
              id TEXT PRIMARY KEY,
              kind TEXT NOT NULL CHECK(kind IN ('human','engine','llm')),
              display_name TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            INSERT INTO actors(id, kind, display_name)
              VALUES ('human:old', 'human', 'Old human');
            """
        )
        dbmod.apply_schema(cx)
        dbmod.apply_schema(cx)  # idempotent
        cx.execute(
            "INSERT INTO actors(id, kind, display_name) VALUES (?, 'service', ?)",
            ("service:voicegate-api", "voicegate"),
        )
        kinds = dict(cx.execute("SELECT id, kind FROM actors").fetchall())
        assert kinds["human:old"] == "human"  # existing rows survive the rebuild
        assert kinds["service:voicegate-api"] == "service"
        assert cx.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        cx.close()


def test_unreadable_amount_is_denied(gate):
    call = ToolCall(
        tool_name="mcp__ledger__post_journal",
        tool_input={"lines": [{"account": "6100", "debit": "lots"}]},
        actor_id=AGENT,
    )
    assert gate.decide(call).reason == "AMOUNT_UNREADABLE"


def test_engine_and_unknown_actors_and_no_map_means_deny(settings):
    gate = ToolGate(settings, load_map(EXAMPLE_MAP))
    engine = gate.decide(_call("journal-small", actor="engine:v1"))
    assert (engine.decision, engine.reason) == ("deny", "ACTOR_NOT_ALLOWED")
    odd = gate.decide(_call("journal-small", actor="root"))
    assert odd.decision == "deny"
    assert _audit(settings)[-1]["payload"]["asserted_actor"] == "root"
    no_map = ToolGate(settings).decide(_call("journal-small"))
    assert (no_map.decision, no_map.reason) == ("deny", "NO_TOOL_GATE_MAP")


def test_actor_in_tool_input_is_ignored(gate, settings):
    call = ToolCall(
        tool_name="mcp__ledger__post_journal",
        tool_input=_payload("journal-large")["tool_input"] | {"actor_id": "human:cfo"},
        actor_id=AGENT,
    )
    assert gate.decide(call).decision == "requires_human_approval"
    assert _audit(settings)[-1]["actor_id"] == AGENT


def test_approval_flow_is_single_use_and_bound_to_the_arguments(gate, settings):
    first = gate.decide(_call("journal-large"))
    again = gate.decide(_call("journal-large"))
    assert again.request_id == first.request_id  # same pending request, new audit row
    assert [r["request_id"] for r in gate.pending()] == [first.request_id]

    with pytest.raises(ToolGateError, match="human"):
        gate.approve(first.request_id, AGENT, "self-approval")
    with pytest.raises(ToolGateError, match="rationale"):
        gate.approve(first.request_id, "human:alice", " ")
    gate.approve(first.request_id, "human:alice", "Matches INV-7781, checked with AP")
    with pytest.raises(ToolGateError, match="already approved"):
        gate.approve(first.request_id, "human:bob", "twice")
    assert gate.pending() == []

    changed = _call("journal-large")
    changed.tool_input["lines"][0]["debit"] = 26000.0
    changed.tool_input["lines"][1]["credit"] = 26000.0
    assert gate.decide(changed).decision == "requires_human_approval"

    retry = gate.decide(_call("journal-large"))
    assert (retry.decision, retry.reason) == ("allow", "APPROVED_BY_HUMAN")
    assert gate.decide(_call("journal-large")).decision == "requires_human_approval"

    types = [r["event_type"] for r in _audit(settings)]
    assert types.count("TOOL_CALL_APPROVED") == 1
    allowed = [r for r in _audit(settings) if r["event_type"] == "TOOL_CALL_ALLOWED"]
    assert allowed[0]["payload"]["approval_request_id"] == first.request_id


def test_approval_expires(gate):
    start = datetime(2026, 4, 30, 12, 0, tzinfo=UTC)
    with fake_now(start):
        rid = gate.decide(_call("journal-large")).request_id
        gate.approve(rid, "human:alice", "ok")
    with fake_now(start + APPROVAL_TTL + timedelta(minutes=1)):
        assert gate.decide(_call("journal-large")).decision == "requires_human_approval"


def test_unknown_request_cannot_be_approved(gate):
    with pytest.raises(ToolGateError, match="No tool-call request"):
        gate.approve("tcr_nope", "human:alice", "ok")


# -- HTTP route -----------------------------------------------------------------


@pytest.fixture
def http(settings: EngineSettings) -> TestClient:
    settings.tool_gate_map = EXAMPLE_MAP
    return TestClient(build_http_app(settings))


def test_route_decides_with_actor_from_header(http):
    body = _payload("journal-large") | {"actor_id": "human:cfo"}
    r = http.post("/gate/tool-call", json=body, headers={"X-Actor-Id": AGENT})
    assert r.status_code == 200
    out = r.json()
    assert out["decision"] == "requires_human_approval"
    assert out["approve_command"].endswith(f'{out["request_id"]} --rationale "<why>"')


def test_route_rejects_missing_actor_and_bad_bodies(http):
    assert http.post("/gate/tool-call", json=_payload("journal-small")).status_code == 400
    headers = {"X-Actor-Id": AGENT}
    assert http.post("/gate/tool-call", json={"x": 1}, headers=headers).status_code == 400
    assert http.post("/gate/tool-call", content=b"{", headers=headers).status_code == 400


def test_route_needs_the_bearer_token_when_configured(settings):
    settings.tool_gate_map = EXAMPLE_MAP
    settings.mcp_auth_token = "s3cret"  # type: ignore[assignment]
    client = TestClient(build_http_app(EngineSettings.model_validate(settings.model_dump())))
    body = _payload("journal-small")
    headers = {"X-Actor-Id": AGENT}
    assert client.post("/gate/tool-call", json=body, headers=headers).status_code == 401
    headers["Authorization"] = "Bearer s3cret"
    assert client.post("/gate/tool-call", json=body, headers=headers).json()["decision"] == "allow"


def test_route_with_a_broken_map_answers_503(settings, tmp_path):
    broken = tmp_path / "broken.yaml"
    broken.write_text("nope")
    settings.tool_gate_map = broken
    client = TestClient(build_http_app(settings))
    r = client.post(
        "/gate/tool-call", json=_payload("journal-small"), headers={"X-Actor-Id": AGENT}
    )
    assert r.status_code == 503


def test_shared_connection_applies_schema_once(settings: EngineSettings, monkeypatch):
    calls = 0
    orig_apply = dbmod.apply_schema

    def counting_apply(cx):
        nonlocal calls
        calls += 1
        return orig_apply(cx)

    monkeypatch.setattr(dbmod, "apply_schema", counting_apply)
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g:
        for _ in range(5):
            assert g.decide(_call("journal-small")).decision == "allow"
    assert calls == 1


def test_http_and_in_process_decisions_are_identical(tmp_path: Path):
    s_direct = EngineSettings(db_path=tmp_path / "direct.db", tool_gate_map=EXAMPLE_MAP)
    s_http = EngineSettings(db_path=tmp_path / "http.db", tool_gate_map=EXAMPLE_MAP)
    inputs = [
        (_payload("journal-small"), AGENT),
        (_payload("journal-large"), AGENT),
        (_payload("payment-customer-funds"), AGENT),
        (_payload("delete-journal"), AGENT),
        ({"tool_name": "mcp__bank__wire", "tool_input": {"amount": 5}}, AGENT),
        (_payload("journal-small"), "human:alice"),
    ]
    http_client = TestClient(build_http_app(s_http))
    with ToolGate(s_direct, load_map(EXAMPLE_MAP)) as direct_gate:
        for body, actor in inputs:
            direct = direct_gate.decide(
                ToolCall(
                    tool_name=body["tool_name"],
                    tool_input=body["tool_input"],
                    actor_id=actor,
                )
            )
            resp = http_client.post(
                "/gate/tool-call",
                json={"tool_name": body["tool_name"], "tool_input": body["tool_input"]},
                headers={"X-Actor-Id": actor},
            )
            assert resp.status_code == 200
            http_out = resp.json()
            assert http_out["decision"] == direct.decision
            assert http_out["reason"] == direct.reason
            assert http_out["rule_text"] == direct.rule_text
            assert http_out["rule_source"] == direct.rule_source
            assert http_out["detail"] == direct.detail
            assert bool(http_out.get("request_id")) == bool(direct.request_id)


def test_toolgate_client_parses_response_and_errors(monkeypatch):
    import io
    import urllib.error
    from email.message import Message

    seen: dict[str, object] = {}

    class FakeResp:
        def __init__(self, payload: dict) -> None:
            self._data = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

    def fake_urlopen(req, timeout=10.0):
        seen["url"] = req.full_url
        seen["actor"] = req.get_header("X-actor-id")
        seen["auth"] = req.get_header("Authorization")
        return FakeResp(
            {
                "decision": "allow",
                "reason": "WITHIN_POLICY",
                "rule_text": "No rule requires a human for this call.",
                "rule_source": "system",
                "detail": "",
                "audit_id": 7,
            }
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = ToolGateClient("http://127.0.0.1:8001", AGENT, auth_token="tok")
    dec = client.decide("mcp__ledger__post_journal", {"amount": 10})
    assert dec.decision == "allow"
    assert dec.reason == "WITHIN_POLICY"
    assert dec.audit_id == 7
    assert seen["url"] == "http://127.0.0.1:8001/gate/tool-call"
    assert seen["actor"] == AGENT
    assert seen["auth"] == "Bearer tok"

    def fail_urlopen(req, timeout=10.0):
        raise urllib.error.HTTPError(
            req.full_url, 503, "Unavailable", Message(), io.BytesIO(b'{"error":"down"}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    with pytest.raises(ToolGateError, match="HTTP 503"):
        client.decide("mcp__ledger__post_journal", {"amount": 10})


def test_multi_thread_use_and_close(settings: EngineSettings):
    from concurrent.futures import ThreadPoolExecutor

    g = ToolGate(settings, load_map(EXAMPLE_MAP))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: g.decide(_call("journal-small")).decision, range(4)))
    assert results == ["allow"] * 4
    g.close()
    assert g.decide(_call("journal-small")).decision == "allow"
    g.close()


def test_toolgate_client_rejects_non_http_schemes():
    for bad in ("file:///etc/passwd", "ftp://example.com/gate", "not-a-url"):
        with pytest.raises(ToolGateError, match="http:// or https://"):
            ToolGateClient(bad, AGENT)


def test_indexed_approval_transitions_and_single_key(gate, settings):
    from closegate_engine.toolgate import approval_key

    call = _call("journal-large")
    first = gate.decide(call)
    assert first.request_id is not None

    cx = dbmod.connect(settings.db_path)
    try:
        row = cx.execute(
            "SELECT approval_key, status, approval_audit_id, consumed_audit_id "
            "FROM toolgate_approvals WHERE request_id=?",
            (first.request_id,),
        ).fetchone()
        assert row["approval_key"] == approval_key(call)
        assert row["status"] == "PENDING"
        assert row["approval_audit_id"] is None
        assert row["consumed_audit_id"] is None

        approve_id = gate.approve(first.request_id, "human:alice", "verified")
        row = cx.execute(
            "SELECT status, approval_audit_id, consumed_audit_id "
            "FROM toolgate_approvals WHERE request_id=?",
            (first.request_id,),
        ).fetchone()
        assert row["status"] == "APPROVED"
        assert row["approval_audit_id"] == approve_id

        allowed = gate.decide(call)
        assert allowed.decision == "allow"
        row = cx.execute(
            "SELECT status, consumed_audit_id FROM toolgate_approvals WHERE request_id=?",
            (first.request_id,),
        ).fetchone()
        assert row["status"] == "CONSUMED"
        assert row["consumed_audit_id"] == allowed.audit_id
    finally:
        cx.close()


def test_expired_approval_distinguished_from_never_existed(gate, settings):
    # Never existed
    fresh = gate.decide(_call("journal-large"))
    assert fresh.decision == "requires_human_approval"
    assert "expired" not in fresh.detail.lower()
    assert _audit(settings)[-1]["payload"]["approval_status"] == "none"

    start = datetime(2026, 4, 30, 12, 0, tzinfo=UTC)
    with fake_now(start):
        gate.approve(fresh.request_id, "human:alice", "ok")

    with fake_now(start + APPROVAL_TTL + timedelta(minutes=1)):
        expired = gate.decide(_call("journal-large"))
        assert expired.decision == "requires_human_approval"
        assert "expired" in expired.detail.lower()
        assert fresh.request_id in expired.detail
        assert _audit(settings)[-1]["payload"]["approval_status"] == "expired"


def test_tampered_index_fails_closed(gate, settings):
    from closegate_engine.toolgate import approval_key

    call = _call("journal-large")
    first = gate.decide(call)
    other_call = _call("payment-customer-funds")
    # Insert a bogus APPROVED index row pointing at a non-approval audit event
    cx = dbmod.connect(settings.db_path)
    try:
        wrong_id = first.audit_id
        with dbmod.tx(cx):
            cx.execute(
                "INSERT INTO toolgate_approvals("
                "request_id, approval_key, request_audit_id, approval_audit_id, "
                "requested_by, approved_by, expires_at, status"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, 'APPROVED')",
                (
                    "tcr_forged",
                    approval_key(other_call),
                    wrong_id,
                    wrong_id,
                    AGENT,
                    "human:mallory",
                    (datetime.now(UTC) + timedelta(hours=24)).isoformat(),
                ),
            )
    finally:
        cx.close()

    res = gate.decide(other_call)
    assert res.decision == "requires_human_approval"
    assert _audit(settings)[-1]["payload"]["approval_status"] == "mismatch"
    assert "missing or invalid" in res.detail.lower() or "disagrees" in res.detail.lower()


def test_resetting_consumed_index_row_fails_closed(gate, settings):
    call = _call("journal-large")
    first = gate.decide(call)
    gate.approve(first.request_id, "human:alice", "one-time approval")
    allowed = gate.decide(call)
    assert (allowed.decision, allowed.reason) == ("allow", "APPROVED_BY_HUMAN")

    # Simulate bug, manual fix-up, or tampering that resets status back to APPROVED.
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            cx.execute(
                "UPDATE toolgate_approvals SET status='APPROVED', consumed_audit_id=NULL "
                "WHERE request_id=?",
                (first.request_id,),
            )
    finally:
        cx.close()

    retry = gate.decide(call)
    assert retry.decision == "requires_human_approval"
    assert _audit(settings)[-1]["payload"]["approval_status"] == "mismatch"
    assert "already consumed" in retry.detail.lower()


def test_backfill_migrates_pre_index_db(settings):
    call = _call("journal-large")
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g:
        first = g.decide(call)
        g.approve(first.request_id, "human:alice", "legacy approval")

    # Simulate pre-index DB by clearing toolgate_approvals only
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            cx.execute("DELETE FROM toolgate_approvals")
    finally:
        cx.close()

    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g2:
        retry = g2.decide(call)
        assert (retry.decision, retry.reason) == ("allow", "APPROVED_BY_HUMAN")


# -- rejection (#93) ------------------------------------------------------------


def test_rejection_is_terminal_and_fingerprint_bound(gate, settings):
    first = gate.decide(_call("journal-large"))
    assert [r["request_id"] for r in gate.pending()] == [first.request_id]

    with pytest.raises(ToolGateError, match="human"):
        gate.reject(first.request_id, AGENT, "self-rejection")
    with pytest.raises(ToolGateError, match="rationale"):
        gate.reject(first.request_id, "human:alice", " ")
    audit_id = gate.reject(first.request_id, "human:alice", "Wrong period; do not post")
    assert gate.pending() == []

    rejected = [r for r in _audit(settings) if r["event_type"] == "TOOL_CALL_REJECTED"]
    assert len(rejected) == 1
    assert rejected[0]["id"] == audit_id
    assert rejected[0]["actor_id"] == "human:alice"
    assert rejected[0]["payload"]["request_id"] == first.request_id
    assert rejected[0]["payload"]["rationale"] == "Wrong period; do not post"

    # Terminal: neither approve nor a second reject can decide it again.
    with pytest.raises(ToolGateError, match="already rejected"):
        gate.approve(first.request_id, "human:bob", "changed my mind")
    with pytest.raises(ToolGateError, match="already rejected"):
        gate.reject(first.request_id, "human:bob", "twice")

    # A byte-identical retry returns the earlier rejection, not a new request.
    retry = gate.decide(_call("journal-large"))
    assert (retry.decision, retry.reason) == ("deny", "REJECTED_BY_HUMAN")
    assert retry.request_id is None
    assert retry.rejected_request_id == first.request_id
    assert retry.rejection_rationale == "Wrong period; do not post"
    assert "Wrong period" in retry.detail
    assert "approve_command" not in retry.to_payload()
    assert gate.pending() == []
    assert _audit(settings)[-1]["payload"]["approval_status"] == "rejected"

    # Any payload change is a genuinely new request.
    changed = _call("journal-large")
    changed.tool_input["lines"][0]["debit"] = 26000.0
    changed.tool_input["lines"][1]["credit"] = 26000.0
    fresh = gate.decide(changed)
    assert fresh.decision == "requires_human_approval"
    assert fresh.request_id != first.request_id
    assert [r["request_id"] for r in gate.pending()] == [fresh.request_id]


def test_reject_after_approve_is_blocked(gate, settings):
    first = gate.decide(_call("journal-large"))
    gate.approve(first.request_id, "human:alice", "checked")
    with pytest.raises(ToolGateError, match="already approved"):
        gate.reject(first.request_id, "human:bob", "too late")
    types = [r["event_type"] for r in _audit(settings)]
    assert types.count("TOOL_CALL_APPROVED") == 1
    assert "TOOL_CALL_REJECTED" not in types


def test_unknown_request_cannot_be_rejected(gate):
    with pytest.raises(ToolGateError, match="No tool-call request"):
        gate.reject("tcr_nope", "human:alice", "no")


def test_approve_and_reject_race_first_decision_wins(settings):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    with ToolGate(settings, load_map(EXAMPLE_MAP)) as gate:
        rid = gate.decide(_call("journal-large")).request_id
    gates = [ToolGate(settings, load_map(EXAMPLE_MAP)) for _ in range(2)]
    barrier = Barrier(2)

    def decide(i: int) -> str:
        barrier.wait(timeout=10)
        try:
            if i == 0:
                gates[i].approve(rid, "human:alice", "ok")
            else:
                gates[i].reject(rid, "human:bob", "no")
        except ToolGateError as exc:
            return f"refused: {exc}"
        return "decided"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(decide, range(2)))
    finally:
        for g in gates:
            g.close()
    assert outcomes.count("decided") == 1
    refused = [o for o in outcomes if o.startswith("refused:")]
    assert len(refused) == 1
    assert "already approved" in refused[0] or "already rejected" in refused[0]
    terminal = [
        r
        for r in _audit(settings)
        if r["event_type"] in ("TOOL_CALL_APPROVED", "TOOL_CALL_REJECTED")
    ]
    assert len(terminal) == 1


def test_cli_reject(gate, settings, monkeypatch):
    from closegate_engine.cli import app as cli_app
    from typer.testing import CliRunner

    rid = gate.decide(_call("journal-large")).request_id
    monkeypatch.setenv("CLOSEGATE_DB_PATH", str(settings.db_path))
    monkeypatch.setenv("CLOSEGATE_ACTOR_ID", "human:alice")
    runner = CliRunner()
    res = runner.invoke(
        cli_app, ["toolgate", "reject", rid, "--rationale", "Duplicate of INV-7781"]
    )
    assert res.exit_code == 0, res.output
    assert "rejected by human:alice" in res.output
    assert gate.pending() == []

    res = runner.invoke(cli_app, ["toolgate", "approve", rid, "--rationale", "undo"])
    assert res.exit_code == 1
    assert "already rejected" in res.output


def test_rejection_survives_index_backfill(settings):
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g:
        rid = g.decide(_call("journal-large")).request_id
        g.reject(rid, "human:alice", "not this period")
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            cx.execute("DELETE FROM toolgate_approvals")
    finally:
        cx.close()
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g2:
        retry = g2.decide(_call("journal-large"))
        assert (retry.decision, retry.reason) == ("deny", "REJECTED_BY_HUMAN")
        assert retry.rejection_rationale == "not this period"
        assert g2.pending() == []


def test_tampered_rejection_index_fails_closed(gate, settings):
    from closegate_engine.toolgate import approval_key

    first = gate.decide(_call("journal-large"))
    other = _call("payment-customer-funds")
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            cx.execute(
                "INSERT INTO toolgate_approvals("
                "request_id, approval_key, request_audit_id, rejection_audit_id, "
                "requested_by, rejected_by, status"
                ") VALUES (?, ?, ?, ?, ?, ?, 'REJECTED')",
                (
                    "tcr_forged",
                    approval_key(other),
                    first.audit_id,
                    first.audit_id,
                    AGENT,
                    "human:mallory",
                ),
            )
    finally:
        cx.close()
    res = gate.decide(other)
    assert res.decision == "requires_human_approval"
    assert _audit(settings)[-1]["payload"]["approval_status"] == "mismatch"


def test_pre_rejection_index_table_is_migrated(settings):
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g:
        rid = g.decide(_call("journal-large")).request_id
    # Downgrade the index to its pre-#93 shape, keeping the pending row.
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            cx.execute(
                "CREATE TABLE toolgate_approvals_old ("
                " request_id TEXT PRIMARY KEY, approval_key TEXT NOT NULL,"
                " request_audit_id INTEGER NOT NULL REFERENCES audit_events(id),"
                " approval_audit_id INTEGER REFERENCES audit_events(id),"
                " requested_by TEXT NOT NULL, approved_by TEXT, expires_at TEXT,"
                " consumed_audit_id INTEGER REFERENCES audit_events(id),"
                " status TEXT NOT NULL CHECK(status IN ('PENDING', 'APPROVED', 'CONSUMED')))"
            )
            cx.execute(
                "INSERT INTO toolgate_approvals_old SELECT request_id, approval_key,"
                " request_audit_id, approval_audit_id, requested_by, approved_by,"
                " expires_at, consumed_audit_id, status FROM toolgate_approvals"
            )
            cx.execute("DROP TABLE toolgate_approvals")
            cx.execute("ALTER TABLE toolgate_approvals_old RENAME TO toolgate_approvals")
    finally:
        cx.close()
    with ToolGate(settings, load_map(EXAMPLE_MAP)) as g2:
        assert [r["request_id"] for r in g2.pending()] == [rid]
        g2.reject(rid, "human:alice", "migrated table still decides")
        assert g2.pending() == []
        assert g2.decide(_call("journal-large")).reason == "REJECTED_BY_HUMAN"
