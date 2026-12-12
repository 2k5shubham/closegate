"""LangGraph + closegate reconciliation review demo.

Spawns the closegate MCP server over stdio (from a local checkout of the
closegate repo), seeds a temporary SQLite database, runs one deterministic
recon pass as the engine, then lets a LangGraph agent review the result:

* every closegate tool is loaded through ``langchain-mcp-adapters``;
* the agent loop is ``langchain.agents.create_agent`` (built on LangGraph);
* ``HumanInTheLoopMiddleware`` pauses the graph before any T1/T2 closegate
  call (confirm/reject/flag/escalate/resolve) and asks a human at the
  terminal to approve or reject it.

The pause is a client-side checkpoint. closegate's policy gate still
evaluates every call server-side under the agent's identity
(``llm:langgraph-demo``) and answers refusals with a ``policy_violation``
envelope carrying verbatim ``rule_text``.

Run with (needs ANTHROPIC_API_KEY)::

    uv run --project templates/langgraph-recon python templates/langgraph-recon/main.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import uuid
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

REPO_ROOT = Path(os.environ.get("CLOSEGATE_REPO", Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(REPO_ROOT / "examples" / "_shared"))
from closegate_local import (  # noqa: E402
    TOOL_TIERS,
    prepare_demo_db,
    server_command,
    server_env,
)

ACTOR_ID = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:langgraph-demo")
MODEL = os.environ.get("CLOSEGATE_AGENT_MODEL", "anthropic:claude-opus-5-5")

# T1/T2 tools pause for a human before they run. T0 tools run freely.
GATED_TOOLS = sorted(t for t, tier in TOOL_TIERS.items() if tier != "T0")

SYSTEM_PROMPT = """\
You are a reconciliation reviewer working through the closegate tools.
closegate enforces policy server-side. If a tool returns policy_violation or
requires_human_approval, quote rule_text and rule_source verbatim, do NOT retry,
and escalate the match to human:controller with escalate_match.
"""

TASK = """\
Review this month's reconciliation:

1. Call generate_close_summary and report the counts by state.
2. Call query_audit with event_type="APPROVAL_REQUIRED" and limit=3 to find
   matches the engine could not auto-confirm.
3. Pick one of those match ids and call confirm_match with a one-line rationale.
4. Finish with a short summary of what closegate allowed and refused.
"""


def mcp_client(db_path: Path, *, actor_id: str = ACTOR_ID) -> MultiServerMCPClient:
    command, args = server_command()
    return MultiServerMCPClient(
        {
            "closegate": {
                "transport": "stdio",
                "command": command,
                "args": args,
                "env": server_env(actor_id, db_path),
            }
        }
    )


def build_agent(model, tools):
    return create_agent(
        model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    name: {"allowed_decisions": ["approve", "reject"]} for name in GATED_TOOLS
                },
                description_prefix="closegate gated action (T1/T2)",
            )
        ],
        checkpointer=InMemorySaver(),
    )


def ask_human(request: dict) -> dict:
    """Turn one HITL action request into an approve/reject decision."""
    if os.environ.get("CLOSEGATE_AUTO_DENY") == "1" or not sys.stdin.isatty():
        return {"type": "reject", "message": "No human operator attached. Escalate instead."}
    print(f"\n[approval] {request['name']} {request['args']}")
    if input("[approval] allow? [y/N] ").strip().lower() in {"y", "yes"}:
        return {"type": "approve"}
    return {"type": "reject", "message": "Operator declined. Escalate instead of retrying."}


async def run(agent, task: str, decide=ask_human) -> dict:
    """Invoke the graph, answering HITL interrupts until it finishes."""
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = await agent.ainvoke({"messages": [("user", task)]}, config)
    while "__interrupt__" in result:
        request = result["__interrupt__"][0].value
        decisions = [decide(r) for r in request["action_requests"]]
        result = await agent.ainvoke(Command(resume={"decisions": decisions}), config)
    return result


async def main() -> int:
    load_dotenv()
    workdir = Path(tempfile.mkdtemp(prefix="closegate-langgraph-"))
    db_path = prepare_demo_db(workdir / "recon.db")
    print(f"[setup] db={db_path} actor={ACTOR_ID} model={MODEL}")

    tools = await mcp_client(db_path).get_tools()
    print(f"[setup] loaded {len(tools)} tools from closegate")

    agent = build_agent(MODEL, tools)
    result = await run(agent, TASK)
    print("\n[run] final agent message:")
    print(result["messages"][-1].content)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
