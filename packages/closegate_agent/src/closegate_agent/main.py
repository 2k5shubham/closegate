"""FastAPI app for the agent service.

Endpoints:
  POST /sessions                  Create a chat session (allocates an llm:* actor).
  POST /chat                      Send a message; returns response or approval envelope.
  POST /matches/{id}/confirm      HUMAN-actor confirmation; goes through engine MCP.
  POST /matches/{id}/reject       HUMAN-actor rejection.
  GET  /entries|/matches/{state}|/exceptions|/audit|/policy|/status   read-proxies.
  GET  /sessions/{id}/traces      latency telemetry for one session.
  GET  /approvals                 pending approvals for one session.
  GET  /healthz                   liveness.

Read endpoints proxy MCP resources rather than touching the engine DB —
this preserves the MCP-as-real-boundary architecture even for UI reads.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import ulid
from closegate_engine.config import load_matching_spec
from closegate_engine.config import load_settings as load_engine_settings
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from closegate_agent import mcp_client
from closegate_agent.agent.loop import chat_turn, chat_turn_stream
from closegate_agent.agent.system_prompt import render_system_prompt
from closegate_agent.config import AgentSettings, load_agent_settings
from closegate_agent.store import db as agent_db
from closegate_agent.store.repos import (
    ChatRepo,
    PendingApprovalRepo,
    SessionRepo,
    TraceRepo,
)

log = logging.getLogger(__name__)


# ---- Caller identity ----------------------------------------------------------


def _caller(request: Request) -> str:
    """The signed-in actor, as resolved by the auth middleware."""
    actor = getattr(request.state, "actor_id", None)
    if not actor:
        raise HTTPException(status_code=401, detail="no signed-in actor")
    return actor


def _is_dev() -> bool:
    """Same rule as the auth middleware's demo fallback."""
    return os.environ.get("CLOSEGATE_ENV", "dev").lower() == "dev"


def _effective_actor(request: Request, override: str | None, path: str) -> str:
    """The actor for ``/mcp/call`` and ``/mcp/read``.

    The ``actor_id`` override in the body is honoured only in dev, with a
    warning. Elsewhere it is refused, so a caller cannot act as anyone else.
    """
    caller = _caller(request)
    if override is None or override == caller:
        return caller
    if not _is_dev():
        raise HTTPException(
            status_code=403,
            detail="actor_id override is only allowed when CLOSEGATE_ENV=dev",
        )
    log.warning("%s: actor_id override %r used by %r (dev only)", path, override, caller)
    return override


# ---- Request/Response shapes ------------------------------------------------


class CreateSessionResponse(BaseModel):
    session_id: str
    human_actor_id: str
    llm_actor_id: str
    model: str


class ChatRequest(BaseModel):
    session_id: str
    message: str


class PendingApprovalOut(BaseModel):
    approval_id: str
    match_id: str
    reason: str
    envelope: dict


class ChatResponseOut(BaseModel):
    response: str
    pending_approvals: list[PendingApprovalOut]
    tool_calls: list[dict]
    duration_ms: float
    total_cost_usd: float | None


class ConfirmRejectRequest(BaseModel):
    session_id: str
    rationale: str


class McpCallRequest(BaseModel):
    tool: str
    args: dict
    # Debug-only override, honoured only when CLOSEGATE_ENV=dev. Otherwise the
    # call runs as the signed-in actor and a request carrying it is refused.
    actor_id: str | None = None


class McpReadRequest(BaseModel):
    uri: str
    actor_id: str | None = None  # same rule as McpCallRequest.actor_id


# Request bodies for escalation / AP write routes. Defined at module scope
# (not nested in create_app) because `from __future__ import annotations` turns
# every annotation into a string FastAPI resolves against module globals at
# OpenAPI-build and request-validation time. A class nested in create_app isn't
# a module global, so it surfaces as an unresolved ForwardRef and 500s the route.
class EscalateRequest(BaseModel):
    session_id: str
    reason: str
    escalated_to: str | None = None


class ResolveEscalationRequest(BaseModel):
    session_id: str
    resolution: str  # RESOLVED_CONFIRM | RESOLVED_REJECT | WITHDRAWN


class ApMatchRequest(BaseModel):
    session_id: str
    po_id: str | None = None


class ApApproveRequest(BaseModel):
    session_id: str
    rationale: str


# ---- App factory -------------------------------------------------------------


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the MCP connection pool on startup and close it on shutdown.

    Sessions are lazy-created on first use; closing the pool sends DELETE
    for every live session before exit.
    """
    await mcp_client.init_pool()
    try:
        yield
    finally:
        await mcp_client.close_pool()


def create_app(settings: AgentSettings | None = None) -> FastAPI:
    settings = settings or load_agent_settings()
    engine_settings = load_engine_settings()
    spec = load_matching_spec(engine_settings.matching_spec_path)
    system_prompt = render_system_prompt(spec)

    app = FastAPI(title="closegate-agent", version="0.1.0", lifespan=_lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Auth: install middleware + /auth/* routes. Backend choice driven
    # by CLOSEGATE_AUTH_BACKEND. See packages/closegate_agent/.../auth/.
    from closegate_agent.auth.middleware import install_auth_middleware
    from closegate_agent.auth.routes import install_auth_routes

    install_auth_middleware(app)
    install_auth_routes(app)

    app.state.settings = settings
    app.state.engine_settings = engine_settings
    app.state.system_prompt = system_prompt

    # Ensure agent.db schema is in place at startup.
    cx = agent_db.connect(settings.db_path)
    try:
        agent_db.apply_schema(cx)
    finally:
        cx.close()

    # ---- Sessions ----

    @app.post("/sessions", response_model=CreateSessionResponse)
    def create_session(request: Request) -> CreateSessionResponse:
        sid = "sess-" + str(ulid.new()).lower()[-12:]
        llm_actor = f"llm:{sid}"
        # The session belongs to the signed-in user; every human action on it
        # reaches the engine under that id.
        human_actor = _caller(request)
        cx = agent_db.connect(settings.db_path)
        try:
            with agent_db.tx(cx):
                SessionRepo.create(cx, sid, human_actor, llm_actor, settings.model)
        finally:
            cx.close()
        return CreateSessionResponse(
            session_id=sid,
            human_actor_id=human_actor,
            llm_actor_id=llm_actor,
            model=settings.model,
        )

    def _owned_session(request: Request, session_id: str) -> dict[str, Any]:
        """Load a session and check the caller owns it (404 / 403)."""
        caller = _caller(request)
        cx = agent_db.connect(settings.db_path)
        try:
            sess = SessionRepo.get(cx, session_id)
        finally:
            cx.close()
        if sess is None:
            raise HTTPException(status_code=404, detail=f"unknown session {session_id}")
        if sess["human_actor_id"] != caller:
            raise HTTPException(status_code=403, detail="session belongs to another user")
        return sess

    # ---- Chat ----

    @app.post("/chat", response_model=ChatResponseOut)
    async def chat(req: ChatRequest, request: Request) -> ChatResponseOut:
        sess = _owned_session(request, req.session_id)

        result = await chat_turn(
            settings=settings,
            session_id=sess["id"],
            llm_actor_id=sess["llm_actor_id"],
            user_message=req.message,
            system_prompt=app.state.system_prompt,
        )
        return ChatResponseOut(
            response=result.text,
            pending_approvals=[
                PendingApprovalOut(
                    approval_id=p.approval_id,
                    match_id=p.match_id,
                    reason=p.reason,
                    envelope=p.envelope,
                )
                for p in result.pending_approvals
            ],
            tool_calls=result.tool_calls,
            duration_ms=result.duration_ms,
            total_cost_usd=result.total_cost_usd,
        )

    # ---- Streaming chat (SSE) ----

    @app.post("/chat/stream")
    async def chat_stream(req: ChatRequest, request: Request):
        """Server-Sent Events stream of agent turn events.

        Each line in the response body is `data: <json>\\n\\n`. The browser
        consumes via fetch() + ReadableStream (EventSource doesn't support
        POST). Event shape lives in agent/loop.py:chat_turn_stream.
        """
        import json as _json

        from sse_starlette.sse import EventSourceResponse

        sess = _owned_session(request, req.session_id)

        async def _gen():
            try:
                async for evt in chat_turn_stream(
                    settings=settings,
                    session_id=sess["id"],
                    llm_actor_id=sess["llm_actor_id"],
                    user_message=req.message,
                    system_prompt=app.state.system_prompt,
                ):
                    yield {"data": _json.dumps(evt)}
            except Exception as exc:
                yield {"data": _json.dumps({"event": "error", "message": repr(exc)})}

        return EventSourceResponse(_gen())

    # ---- Human-actor confirm / reject ----

    async def _human_act(
        request: Request, match_id: str, action: str, body: ConfirmRejectRequest
    ) -> dict[str, Any]:
        sess = _owned_session(request, body.session_id)

        tool = "confirm_match" if action == "confirm" else "reject_match"
        out = await mcp_client.call_tool(
            settings.engine_mcp_url,
            tool,
            {"match_id": match_id, "rationale": body.rationale},
            actor_id=sess["human_actor_id"],
        )
        # Resolve any pending approval for this match in this session.
        cx = agent_db.connect(settings.db_path)
        try:
            with agent_db.tx(cx):
                pa = PendingApprovalRepo.get_by_match(cx, match_id, body.session_id)
                if pa:
                    PendingApprovalRepo.resolve(
                        cx,
                        pa["id"],
                        action="approved" if action == "confirm" else "rejected",
                        rationale=body.rationale,
                    )
                ChatRepo.append(
                    cx,
                    body.session_id,
                    "user",
                    {
                        "system_action": action,
                        "match_id": match_id,
                        "rationale": body.rationale,
                        "result": out,
                    },
                )
        finally:
            cx.close()
        return out

    @app.post("/matches/{match_id}/confirm")
    async def confirm_match(match_id: str, body: ConfirmRejectRequest, request: Request):
        return await _human_act(request, match_id, "confirm", body)

    @app.post("/matches/{match_id}/reject")
    async def reject_match(match_id: str, body: ConfirmRejectRequest, request: Request):
        return await _human_act(request, match_id, "reject", body)

    # ---- Read proxies (MCP resources, as the signed-in actor) ----
    # Reads go to the engine under the caller's id, so reads that the engine
    # records (audit queries among them) are attributable.

    @app.get("/policy")
    async def get_policy(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://policy", _caller(request)
        )

    @app.get("/status")
    async def get_status(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://status", _caller(request)
        )

    @app.get("/exceptions")
    async def get_exceptions(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://exceptions", _caller(request)
        )

    @app.get("/matches/{state}")
    async def get_matches(request: Request, state: str):
        """All matches in `state`, following the resource's pagination.

        The engine pages `recon://matches/{state}` (20 per page); the
        workspace list needs every item so its count agrees with the KPI.
        Capped at 50 pages as a safety bound.
        """
        first = await mcp_client.read_resource(
            settings.engine_mcp_url, f"recon://matches/{state}", _caller(request)
        )
        if not isinstance(first, dict) or "items" not in first:
            return first
        items = list(first["items"])
        offset = first.get("next_offset")
        for _ in range(50):
            if offset is None:
                break
            page = await mcp_client.read_resource(
                settings.engine_mcp_url, f"recon://matches/{state}/{offset}", _caller(request)
            )
            if not isinstance(page, dict) or "items" not in page:
                break
            items.extend(page["items"])
            offset = page.get("next_offset")
        return {**first, "items": items, "limit": len(items), "next_offset": offset}

    @app.get("/entries/{entry_id}")
    async def get_entry(request: Request, entry_id: str):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, f"recon://entry/{entry_id}", _caller(request)
        )

    @app.get("/match/{match_id}")
    async def get_match(request: Request, match_id: str):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, f"recon://match/{match_id}", _caller(request)
        )

    @app.get("/audit")
    async def get_audit(
        request: Request,
        since: str | None = None,
        until: str | None = None,
        actor_id: str | None = None,
        event_type: str | None = None,
        limit: int = 50,
    ):
        """Audit feed.

        With no filters, returns the recent-20 page (cheap; same as before).
        With any filter, dispatches to the engine's `query_audit` MCP tool —
        backed by AuditRepo.filter, so the engine controls limits and
        consistency. Used by the Advanced tab's audit viewer.
        """
        if not (since or until or actor_id or event_type) and limit == 50:
            return await mcp_client.read_resource(
                settings.engine_mcp_url, "recon://audit", _caller(request)
            )
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "query_audit",
            {
                "since": since,
                "until": until,
                "filter_actor_id": actor_id,
                "event_type": event_type,
                "limit": limit,
            },
            actor_id=_caller(request),
        )

    @app.get("/audit/match/{match_id}")
    async def get_audit_for_match(request: Request, match_id: str):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, f"recon://audit/match/{match_id}", _caller(request)
        )

    @app.get("/entries")
    async def get_entries(request: Request, offset: int = 0):
        if offset == 0:
            return await mcp_client.read_resource(
                settings.engine_mcp_url, "recon://entries", _caller(request)
            )
        return await mcp_client.read_resource(
            settings.engine_mcp_url, f"recon://entries/{offset}", _caller(request)
        )

    # ---- Multi-tz close-overlap (M2.4) ----

    @app.get("/entity-overlap")
    async def get_entity_overlap(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://entity-overlap", _caller(request)
        )

    @app.get("/entities")
    async def get_entities(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://entities", _caller(request)
        )

    @app.get("/kpi-history")
    async def get_kpi_history(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://kpi-history", _caller(request)
        )

    # ---- Anomaly signals (M2.5) ----

    @app.get("/anomalies")
    async def get_anomalies(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "recon://anomalies", _caller(request)
        )

    # ---- Manager escalation (M2.6) ----

    @app.post("/matches/{match_id}/escalate")
    async def escalate_match_endpoint(match_id: str, body: EscalateRequest, request: Request):
        sess = _owned_session(request, body.session_id)
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "escalate_match",
            {
                "match_id": match_id,
                "reason": body.reason,
                "escalated_to": body.escalated_to,
            },
            actor_id=sess["human_actor_id"],
        )

    @app.get("/escalations")
    async def list_escalations(request: Request, escalated_to: str | None = None):
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "list_pending_escalations",
            {"escalated_to": escalated_to},
            actor_id=_caller(request),
        )

    @app.patch("/escalations/{escalation_id}/resolve")
    async def resolve_escalation_endpoint(
        escalation_id: str, body: ResolveEscalationRequest, request: Request
    ):
        sess = _owned_session(request, body.session_id)
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "resolve_escalation",
            {"escalation_id": escalation_id, "resolution": body.resolution},
            actor_id=sess["human_actor_id"],
        )

    # ---- AP 3-way match (M3.5 — AP queue UI) ----

    @app.get("/ap/summary")
    async def get_ap_summary(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "ap://summary", _caller(request)
        )

    @app.get("/ap/invoices")
    async def get_ap_invoices(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "ap://invoices", _caller(request)
        )

    @app.get("/ap/invoice/{invoice_id}")
    async def get_ap_invoice(request: Request, invoice_id: str):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, f"ap://invoice/{invoice_id}", _caller(request)
        )

    @app.get("/ap/kpi-history")
    async def get_ap_kpi_history(request: Request):
        return await mcp_client.read_resource(
            settings.engine_mcp_url, "ap://kpi-history", _caller(request)
        )

    # ---- AP write actions (M3 batch flow) ----

    @app.post("/ap/invoice/{invoice_id}/match")
    async def ap_invoice_match(invoice_id: str, body: ApMatchRequest, request: Request):
        """Run the deterministic three-way matcher against one invoice (T0)."""
        sess = _owned_session(request, body.session_id)
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "ap_match_three_way",
            {"invoice_id": invoice_id, "po_id": body.po_id},
            actor_id=sess["human_actor_id"],
        )

    @app.post("/ap/invoice/{invoice_id}/approve")
    async def ap_invoice_approve(invoice_id: str, body: ApApproveRequest, request: Request):
        """Approve an invoice for payment (T2 — gate enforces approver ≠ requestor)."""
        sess = _owned_session(request, body.session_id)
        return await mcp_client.call_tool(
            settings.engine_mcp_url,
            "ap_approve_invoice_for_payment",
            {"invoice_id": invoice_id, "rationale": body.rationale},
            actor_id=sess["human_actor_id"],
        )

    # ---- MCP introspection (Advanced tab) ----

    @app.get("/mcp/tools")
    async def mcp_tools(request: Request):
        return {
            "tools": await mcp_client.list_tools(settings.engine_mcp_url, _caller(request)),
        }

    @app.get("/mcp/resources")
    async def mcp_resources(request: Request):
        return await mcp_client.list_resources(settings.engine_mcp_url, _caller(request))

    @app.post("/mcp/call")
    async def mcp_call(req: McpCallRequest, request: Request):
        actor = _effective_actor(request, req.actor_id, "/mcp/call")
        return await mcp_client.call_tool(
            settings.engine_mcp_url, req.tool, req.args, actor_id=actor
        )

    @app.post("/mcp/read")
    async def mcp_read(req: McpReadRequest, request: Request):
        actor = _effective_actor(request, req.actor_id, "/mcp/read")
        return await mcp_client.read_resource(settings.engine_mcp_url, req.uri, actor_id=actor)

    # ---- Telemetry / approvals ----

    @app.get("/sessions/{session_id}/traces")
    def session_traces(session_id: str, request: Request):
        _owned_session(request, session_id)
        cx = agent_db.connect(settings.db_path)
        try:
            return {"items": TraceRepo.for_session(cx, session_id)}
        finally:
            cx.close()

    @app.get("/sessions/{session_id}/messages")
    def session_messages(session_id: str, request: Request):
        _owned_session(request, session_id)
        cx = agent_db.connect(settings.db_path)
        try:
            return {"items": ChatRepo.for_session(cx, session_id)}
        finally:
            cx.close()

    @app.get("/approvals")
    def approvals(request: Request, session_id: str | None = None):
        # One session: the caller must own it. No session: the caller's own
        # sessions only, except in dev where the demo lists every session.
        if session_id:
            _owned_session(request, session_id)
            owner = None
        else:
            owner = None if _is_dev() else _caller(request)
        cx = agent_db.connect(settings.db_path)
        try:
            return {"items": PendingApprovalRepo.list_pending(cx, session_id, human_actor_id=owner)}
        finally:
            cx.close()

    @app.get("/healthz")
    def healthz():
        return {
            "status": "ok",
            "environment": settings.environment,
            "version": "0.1.0",
            "mcp_pool": mcp_client.pool_stats(),
        }

    # ---- Impact calculator (M7 F.3) ----
    #
    # Powers the workspace's RoiWidget in the Advanced tab. Pure
    # computation — no engine state changes; safe to expose to
    # authenticated browser users.
    @app.get("/impact-calc")
    def impact_calc(
        pack: str = "saas",
        fte_count: int = 5,
        hourly_rate_usd: str = "125",
        close_days: int = 6,
    ):
        from decimal import Decimal as _Decimal

        from closegate_engine.impact import ImpactInputs, calculate

        try:
            inputs = ImpactInputs(
                pack=pack,
                fte_count=fte_count,
                hourly_rate_usd=_Decimal(hourly_rate_usd),
                close_days=close_days,
            )
            return calculate(inputs).to_dict()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ---- Eval results (Advanced tab) ----

    EVAL_RESULTS_DIR = Path("evals/results")

    @app.get("/eval/runs")
    def eval_runs():
        if not EVAL_RESULTS_DIR.exists():
            return {"runs": []}
        runs = sorted(
            (d.name for d in EVAL_RESULTS_DIR.iterdir() if d.is_dir() and d.name != "latest"),
            reverse=True,
        )
        return {"runs": list(runs)}

    @app.get("/eval/latest")
    def eval_latest():
        latest = EVAL_RESULTS_DIR / "latest"
        if not latest.exists():
            raise HTTPException(status_code=404, detail="no eval runs yet")
        report_json = latest / "report.json"
        if not report_json.exists():
            raise HTTPException(status_code=404, detail="report.json missing")
        import json as _json

        return _json.loads(report_json.read_text())

    @app.get("/eval/runs/{run_id}")
    def eval_run_detail(run_id: str):
        path = EVAL_RESULTS_DIR / run_id / "report.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"unknown run {run_id}")
        import json as _json

        return _json.loads(path.read_text())

    return app
