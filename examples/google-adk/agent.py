"""Google ADK + closegate through McpToolset, with tool confirmation.

Two ``McpToolset`` instances point at the same closegate server command:

* ``read_only``: T0 tools (summary, investigation, audit query), no prompt;
* ``gated``: T1/T2 tools (confirm/reject/flag/escalate/resolve) with
  ``require_confirmation=True``, so ADK pauses with an
  ``adk_request_confirmation`` event before each call and resumes when the
  client answers with a ``ToolConfirmation``.

ADK's ``require_confirmation`` callable sees only the call arguments, not
the tool name, which is why the split is done with two filtered toolsets.

The confirmation is a client-side checkpoint. closegate still runs every
call through its policy gate under the agent's identity
(``llm:adk-agent``) and answers refusals with a ``policy_violation``
envelope carrying verbatim ``rule_text``.

Run (needs GOOGLE_API_KEY, or Vertex AI credentials)::

    uv run --project examples/google-adk python examples/google-adk/agent.py

Set ``CLOSEGATE_AUTO_DENY=1`` to reject every gated call without prompting.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from google.genai import types

from mcp import StdioServerParameters

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
from closegate_local import (  # noqa: E402
    TOOL_TIERS,
    prepare_demo_db,
    server_command,
    server_env,
)

ACTOR_ID = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:adk-agent")
MODEL = os.environ.get("ADK_MODEL", "gemini-2.5-flash")
CONFIRMATION_CALL = "adk_request_confirmation"

READ_ONLY_TOOLS = sorted(
    t for t, tier in TOOL_TIERS.items() if tier == "T0" and t != "run_recon_pass"
)
GATED_TOOLS = sorted(t for t, tier in TOOL_TIERS.items() if tier != "T0")

INSTRUCTION = """\
You are a finance operations agent working through the closegate tools.
closegate enforces policy server-side. When a tool returns policy_violation or
requires_human_approval, quote rule_text and rule_source verbatim, do not
retry, and escalate the match to human:controller with escalate_match.
"""

TASK = """\
1. Call generate_close_summary and report the counts by state.
2. Call query_audit with event_type="APPROVAL_REQUIRED" and limit=3, pick one
   match id from the results and call confirm_match with a one-line rationale.
3. Summarise what closegate allowed and refused in two sentences.
"""


def _connection(db_path: Path, actor_id: str) -> StdioConnectionParams:
    command, args = server_command()
    return StdioConnectionParams(
        server_params=StdioServerParameters(
            command=command, args=args, env=server_env(actor_id, db_path)
        ),
        timeout=60,  # `uv run` may sync the repo env on first launch
    )


def build_toolsets(db_path: Path, *, actor_id: str = ACTOR_ID) -> list[McpToolset]:
    return [
        McpToolset(connection_params=_connection(db_path, actor_id), tool_filter=READ_ONLY_TOOLS),
        McpToolset(
            connection_params=_connection(db_path, actor_id),
            tool_filter=GATED_TOOLS,
            require_confirmation=True,
        ),
    ]


def build_agent(toolsets: list[McpToolset], model=MODEL) -> LlmAgent:
    return LlmAgent(
        name="closegate_recon",
        model=model,
        instruction=INSTRUCTION,
        tools=list(toolsets),
    )


def confirmation_requests(events) -> list[types.FunctionCall]:
    """The adk_request_confirmation calls ADK emitted in a batch of events."""
    return [
        fc for e in events for fc in (e.get_function_calls() or []) if fc.name == CONFIRMATION_CALL
    ]


def confirmation_reply(call: types.FunctionCall, confirmed: bool) -> types.Content:
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=call.id,
                    name=CONFIRMATION_CALL,
                    response={"confirmed": confirmed},
                )
            )
        ],
    )


def ask_human(call: types.FunctionCall) -> bool:
    original = (call.args or {}).get("originalFunctionCall", {})
    if os.environ.get("CLOSEGATE_AUTO_DENY") == "1" or not sys.stdin.isatty():
        return False
    print(f"\n[approval] {original.get('name')} {original.get('args')}")
    return input("[approval] allow? [y/N] ").strip().lower() in {"y", "yes"}


async def run(runner: InMemoryRunner, task: str, decide=ask_human) -> list:
    """Run the task, answering confirmation requests until the agent finishes."""
    session = await runner.session_service.create_session(
        app_name=runner.app_name, user_id="operator"
    )
    message = types.Content(role="user", parts=[types.Part(text=task)])
    events: list = []
    while message is not None:
        batch = [
            e
            async for e in runner.run_async(
                user_id="operator", session_id=session.id, new_message=message
            )
        ]
        events.extend(batch)
        pending = confirmation_requests(batch)
        message = None
        if pending:
            # One reply per pause; ADK resumes the paused call on receipt.
            message = confirmation_reply(pending[0], decide(pending[0]))
    return events


async def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="closegate-adk-"))
    db_path = prepare_demo_db(workdir / "recon.db")
    print(f"[setup] db={db_path} actor={ACTOR_ID} model={MODEL}")

    toolsets = build_toolsets(db_path)
    runner = InMemoryRunner(agent=build_agent(toolsets), app_name="closegate_recon")
    try:
        events = await run(runner, TASK)
        for event in events:
            if event.is_final_response() and event.content and event.content.parts:
                print("".join(p.text or "" for p in event.content.parts))
    finally:
        for ts in toolsets:
            await ts.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
