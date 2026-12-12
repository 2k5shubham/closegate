"""Agent loop driving the Claude Agent SDK.

Each chat turn:
  1. Build ClaudeAgentOptions:
       system_prompt = recon_operator skill rendered with verbatim spec text
       mcp_servers   = {"recon": http://engine_mcp_url, headers={X-Actor-Id: llm:<sess>}}
       allowed_tools = the seven recon tools (engine MCP)
       model         = configured model
  2. Stream messages from claude_agent_sdk.query(...).
  3. For each AssistantMessage:
       - persist text content to chat_messages
       - record per-turn latency in agent_traces
       - inspect tool-result blocks for `policy_violation: REQUIRE_APPROVAL`;
         when found, persist a pending_approvals row and surface the envelope.
  4. Return a ChatResponse to the caller.

The loop never holds credentials to call confirm_match successfully — its
identity is `llm:<session_id>` and the SoD check inside the engine prevents
self-confirmation. Above-threshold human confirmations come through a
different REST endpoint that uses the human actor.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any

import ulid
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    query,
)
from claude_agent_sdk.types import McpHttpServerConfig

from closegate_agent.config import AgentSettings
from closegate_agent.mcp_client import engine_headers
from closegate_agent.store import db as agent_db
from closegate_agent.store.repos import ChatRepo, PendingApprovalRepo, TraceRepo

log = logging.getLogger(__name__)


# Engine MCP tool names the agent is allowed to call. Anything not on this list
# is rejected by the SDK before reaching the model. The recon prefix matches
# the mcp server alias below.
RECON_TOOL_NAMES = [
    "mcp__recon__run_recon_pass",
    "mcp__recon__propose_match",
    "mcp__recon__confirm_match",
    "mcp__recon__reject_match",
    "mcp__recon__flag_exception",
    "mcp__recon__investigate_exception",
    "mcp__recon__generate_close_summary",
]


@dataclass
class PendingApprovalSummary:
    approval_id: str
    match_id: str
    reason: str
    envelope: dict


@dataclass
class ChatResponse:
    text: str
    pending_approvals: list[PendingApprovalSummary]
    tool_calls: list[dict]
    duration_ms: float
    total_cost_usd: float | None
    raw_messages: list[dict]


def build_options(
    *,
    settings: AgentSettings,
    system_prompt: str,
    llm_actor_id: str,
    sdk_session_id: str | None = None,
    resume: str | None = None,
) -> ClaudeAgentOptions:
    """Build ClaudeAgentOptions configured for this engine + actor identity."""
    mcp_server: McpHttpServerConfig = {
        "type": "http",
        "url": settings.engine_mcp_url,
        "headers": engine_headers(llm_actor_id),
    }
    return ClaudeAgentOptions(
        system_prompt=system_prompt,
        mcp_servers={"recon": mcp_server},
        allowed_tools=RECON_TOOL_NAMES,
        model=settings.model,
        permission_mode="bypassPermissions",  # the engine policy gate is the real authority
        session_id=sdk_session_id,
        resume=resume,
        max_turns=20,
        # No partial-message streaming for now; we collect full assistant turns.
        include_partial_messages=False,
    )


def _is_approval_envelope(content: Any) -> tuple[bool, dict | None]:
    """Detect whether a tool-result content block carries `requires_human_approval`.

    Returns (matched, envelope_dict).
    """
    if isinstance(content, dict):
        if content.get("requires_human_approval"):
            return True, content
        return False, None
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            return False, None
        if isinstance(parsed, dict) and parsed.get("requires_human_approval"):
            return True, parsed
    if isinstance(content, list):
        # Tool-result blocks may be a list of content items (TextContent dicts).
        for item in content:
            matched, env = _is_approval_envelope(item)
            if matched:
                return True, env
            if isinstance(item, dict) and item.get("type") == "text":
                matched, env = _is_approval_envelope(item.get("text", ""))
                if matched:
                    return True, env
    return False, None


def _summarize_text_blocks(blocks: list[Any]) -> str:
    out: list[str] = []
    for b in blocks:
        if isinstance(b, TextBlock):
            out.append(b.text)
    return "\n".join(out).strip()


async def chat_turn(
    *,
    settings: AgentSettings,
    session_id: str,
    llm_actor_id: str,
    user_message: str,
    system_prompt: str,
) -> ChatResponse:
    """Run a single chat turn through the Claude Agent SDK.

    `session_id` is the agent.db row id; `llm_actor_id` is the engine-side
    identifier carried via X-Actor-Id on every MCP call.
    """
    cx = agent_db.connect(settings.db_path)
    try:
        agent_db.apply_schema(cx)

        # Persist the user message immediately.
        ChatRepo.append(cx, session_id, "user", {"text": user_message})

        # Choose the next turn number from existing traces.
        prior = cx.execute(
            "SELECT COALESCE(MAX(turn_number), 0) FROM agent_traces WHERE session_id=?",
            (session_id,),
        ).fetchone()[0]
        turn_number = prior + 1

        options = build_options(
            settings=settings,
            system_prompt=system_prompt,
            llm_actor_id=llm_actor_id,
        )

        text_segments: list[str] = []
        tool_calls: list[dict] = []
        pending: list[PendingApprovalSummary] = []
        raw_messages: list[dict] = []
        result_msg: ResultMessage | None = None

        turn_start = time.perf_counter()

        async for msg in query(prompt=user_message, options=options):
            raw_messages.append({"type": type(msg).__name__})
            if isinstance(msg, AssistantMessage):
                # Save text + each tool use.
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        text_segments.append(block.text)
                        ChatRepo.append(cx, session_id, "assistant", {"text": block.text})
                    elif isinstance(block, ToolUseBlock):
                        tool_calls.append(
                            {
                                "tool": block.name,
                                "input": block.input,
                                "id": block.id,
                            }
                        )
                        ChatRepo.append(
                            cx,
                            session_id,
                            "tool_use",
                            {
                                "tool": block.name,
                                "input": block.input,
                                "id": block.id,
                            },
                        )
                # Per-turn telemetry.
                usage = msg.usage if msg.usage else None
                if usage:
                    cache_read = usage.get("cache_read_input_tokens")
                    cache_creation = usage.get("cache_creation_input_tokens")
                    input_tokens = usage.get("input_tokens")
                    output_tokens = usage.get("output_tokens")
                else:
                    cache_read = cache_creation = input_tokens = output_tokens = None
                # We don't yet know per-message latency from the SDK; use cumulative.
                TraceRepo.record(
                    cx,
                    session_id,
                    turn_number,
                    "agent_turn",
                    latency_ms=(time.perf_counter() - turn_start) * 1000,
                    cache_read_tokens=cache_read,
                    cache_creation_tokens=cache_creation,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            else:
                # UserMessage carries tool_result blocks we want to inspect for envelopes.
                content = getattr(msg, "content", None)
                if content:
                    for block in content:
                        if isinstance(block, ToolResultBlock):
                            ChatRepo.append(
                                cx,
                                session_id,
                                "tool_result",
                                {
                                    "tool_use_id": block.tool_use_id,
                                    "content": _serialize_block_content(block.content),
                                },
                            )
                            matched, env = _is_approval_envelope(
                                _serialize_block_content(block.content)
                            )
                            if matched and env:
                                approval = _persist_pending_approval(cx, session_id, env)
                                pending.append(approval)
                if isinstance(msg, ResultMessage):
                    result_msg = msg

        total_ms = (time.perf_counter() - turn_start) * 1000
        final_text = "\n".join(s for s in text_segments if s).strip()
        cost = result_msg.total_cost_usd if result_msg else None

        return ChatResponse(
            text=final_text,
            pending_approvals=pending,
            tool_calls=tool_calls,
            duration_ms=total_ms,
            total_cost_usd=cost,
            raw_messages=raw_messages,
        )
    finally:
        cx.close()


# --- Streaming variant ------------------------------------------------------
#
# `chat_turn_stream` is an async generator that yields event dicts as the
# SDK loop progresses. The /chat/stream SSE endpoint forwards each event to
# the browser so the user can watch the agent's "thinking" — tool calls
# starting, returning, refusals being composed — instead of waiting blind.
#
# Event schema (each yielded as `{"event": str, ...}`):
#   started        {turn_number}
#   text           {text}                           # one finalized assistant text block
#   tool_use       {id, tool, input}                # agent kicked off a tool call
#   tool_result    {id, ok, brief, raw, requires_human_approval}
#   approval       {approval_id, match_id, reason, envelope}
#   done           {duration_ms, tool_calls, cost_usd, pending_approvals[]}
#   error          {message}


def _brief_tool_result(content: Any) -> str:
    """One-line human summary of a tool result for the live UI trace."""
    parsed = content
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and first.get("type") == "text":
            try:
                parsed = json.loads(first.get("text", ""))
            except (json.JSONDecodeError, TypeError):
                parsed = first.get("text", "")
    if isinstance(parsed, dict):
        if "policy_violation" in parsed:
            pv = parsed["policy_violation"]
            return f"policy_violation: {pv.get('reason', '?')}"
        if "requires_human_approval" in parsed:
            return "requires human approval"
        if "summary" in parsed:
            return str(parsed["summary"])[:120]
        if "narrative" in parsed:
            return str(parsed["narrative"])[:120]
        if "state" in parsed:
            return f"state: {parsed['state']}"
        if "match" in parsed and isinstance(parsed["match"], dict):
            m = parsed["match"]
            # amount_usd arrives from the MCP layer as a JSON string (Decimal-canonical)
            # — render verbatim without float-formatting.
            amount = m.get("amount_usd", "0")
            return f"match {m.get('id', '?')[:8]}… {m.get('match_type', '')} ${amount}"
    if isinstance(parsed, str):
        return parsed[:120]
    return "ok"


async def chat_turn_stream(
    *,
    settings: AgentSettings,
    session_id: str,
    llm_actor_id: str,
    user_message: str,
    system_prompt: str,
):
    """Streaming counterpart to chat_turn. Yields event dicts.

    Same persistence semantics: chat_messages, agent_traces, pending_approvals
    are written as the loop progresses. The final text and metadata are
    delivered both inline (via text/tool_use events) and in the closing
    `done` event for clients that want a single summary.
    """
    cx = agent_db.connect(settings.db_path)
    try:
        agent_db.apply_schema(cx)
        ChatRepo.append(cx, session_id, "user", {"text": user_message})
        prior = cx.execute(
            "SELECT COALESCE(MAX(turn_number), 0) FROM agent_traces WHERE session_id=?",
            (session_id,),
        ).fetchone()[0]
        turn_number = prior + 1

        options = build_options(
            settings=settings,
            system_prompt=system_prompt,
            llm_actor_id=llm_actor_id,
        )

        text_segments: list[str] = []
        tool_calls: list[dict] = []
        pending: list[PendingApprovalSummary] = []
        result_msg: ResultMessage | None = None
        turn_start = time.perf_counter()

        yield {"event": "started", "turn_number": turn_number}

        try:
            async for msg in query(prompt=user_message, options=options):
                if isinstance(msg, AssistantMessage):
                    for block in msg.content:
                        if isinstance(block, TextBlock):
                            text_segments.append(block.text)
                            ChatRepo.append(cx, session_id, "assistant", {"text": block.text})
                            yield {"event": "text", "text": block.text}
                        elif isinstance(block, ToolUseBlock):
                            entry = {"tool": block.name, "input": block.input, "id": block.id}
                            tool_calls.append(entry)
                            ChatRepo.append(cx, session_id, "tool_use", entry)
                            yield {
                                "event": "tool_use",
                                "id": block.id,
                                "tool": block.name,
                                "input": block.input,
                            }
                    usage = msg.usage if msg.usage else None
                    TraceRepo.record(
                        cx,
                        session_id,
                        turn_number,
                        "agent_turn",
                        latency_ms=(time.perf_counter() - turn_start) * 1000,
                        cache_read_tokens=usage.get("cache_read_input_tokens") if usage else None,
                        cache_creation_tokens=usage.get("cache_creation_input_tokens")
                        if usage
                        else None,
                        input_tokens=usage.get("input_tokens") if usage else None,
                        output_tokens=usage.get("output_tokens") if usage else None,
                    )
                else:
                    content = getattr(msg, "content", None)
                    if content:
                        for block in content:
                            if isinstance(block, ToolResultBlock):
                                serialized = _serialize_block_content(block.content)
                                ChatRepo.append(
                                    cx,
                                    session_id,
                                    "tool_result",
                                    {
                                        "tool_use_id": block.tool_use_id,
                                        "content": serialized,
                                    },
                                )
                                matched, env = _is_approval_envelope(serialized)
                                yield {
                                    "event": "tool_result",
                                    "id": block.tool_use_id,
                                    "ok": not matched,
                                    "brief": _brief_tool_result(serialized),
                                    "requires_human_approval": matched,
                                }
                                if matched and env:
                                    approval = _persist_pending_approval(cx, session_id, env)
                                    pending.append(approval)
                                    yield {
                                        "event": "approval",
                                        "approval_id": approval.approval_id,
                                        "match_id": approval.match_id,
                                        "reason": approval.reason,
                                        "envelope": approval.envelope,
                                    }
                    if isinstance(msg, ResultMessage):
                        result_msg = msg
        except Exception as exc:
            log.exception("chat_turn_stream failed")
            yield {"event": "error", "message": repr(exc)}

        total_ms = (time.perf_counter() - turn_start) * 1000
        cost = result_msg.total_cost_usd if result_msg else None
        yield {
            "event": "done",
            "duration_ms": round(total_ms, 1),
            "tool_calls": len(tool_calls),
            "cost_usd": cost,
            "pending_approvals": [
                {
                    "approval_id": p.approval_id,
                    "match_id": p.match_id,
                    "reason": p.reason,
                    "envelope": p.envelope,
                }
                for p in pending
            ],
            "final_text": "\n".join(s for s in text_segments if s).strip(),
        }
    finally:
        cx.close()


def _serialize_block_content(content: Any) -> Any:
    """Convert tool-result content into JSON-serializable form for storage/inspection."""
    if content is None or isinstance(content, (str, int, float, bool, list, dict)):
        return content
    if hasattr(content, "model_dump"):
        return content.model_dump()
    if isinstance(content, list):
        return [_serialize_block_content(c) for c in content]
    return str(content)


def _persist_pending_approval(cx, session_id: str, envelope: dict) -> PendingApprovalSummary:
    """Persist a pending_approvals row from a tool-response envelope."""
    match_id = envelope.get("match", {}).get("id") or "unknown"
    pv = envelope.get("policy_violation", {})
    reason = pv.get("reason", "UNKNOWN")
    approval_id = str(ulid.new())
    PendingApprovalRepo.create(cx, approval_id, session_id, match_id, reason, envelope)
    return PendingApprovalSummary(
        approval_id=approval_id,
        match_id=match_id,
        reason=reason,
        envelope=envelope,
    )
