"""OpenAI Agents SDK + closegate over MCPServerStdio, with tool approvals.

``MCPServerStdio`` spawns the closegate MCP server and exposes its tools
to the agent. ``require_approval`` marks the gated tools (T1/T2) so the
run pauses with an interruption before they execute; a human at the
terminal approves or rejects each one, then the run resumes from
``result.to_state()``.

As with every closegate integration, the approval prompt is a client-side
checkpoint only. The server's policy gate still evaluates each call under
the agent's identity (``llm:openai-agent``), so even an approved call can
come back as a ``policy_violation`` / ``requires_human_approval`` envelope
with the verbatim rule text.

Run (needs OPENAI_API_KEY)::

    uv run --project examples/openai-agents python examples/openai-agents/agent.py

Set ``CLOSEGATE_AUTO_DENY=1`` to reject every gated call without prompting.
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from agents import Agent, Runner
from agents.mcp import MCPServerStdio, create_static_tool_filter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
from closegate_local import (  # noqa: E402
    TOOL_TIERS,
    prepare_demo_db,
    server_command,
    server_env,
)

ACTOR_ID = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:openai-agent")
MODEL = os.environ.get("OPENAI_MODEL", "gpt-4.1")

# Expose only the reconciliation tools (the server also registers ap_* tools).
EXPOSED_TOOLS = sorted(t for t in TOOL_TIERS if t != "run_recon_pass")
GATED_TOOLS = sorted(t for t in EXPOSED_TOOLS if TOOL_TIERS[t] != "T0")

INSTRUCTIONS = """\
You are a finance operations agent working through the closegate tools.
closegate enforces policy server-side. When a tool returns policy_violation
or requires_human_approval, quote rule_text and rule_source verbatim, do not
retry, and escalate the match to human:controller with escalate_match.
"""

TASK = """\
1. Call generate_close_summary and report the counts by state.
2. Call query_audit with event_type="MATCH_PROPOSED" and limit=5 to find
   recent proposals, then call confirm_match on one of those match ids with a
   one-line rationale.
3. Summarise what happened in two sentences.
"""


def build_server(db_path: Path, *, actor_id: str = ACTOR_ID) -> MCPServerStdio:
    command, args = server_command()
    return MCPServerStdio(
        name="closegate",
        params={"command": command, "args": args, "env": server_env(actor_id, db_path)},
        cache_tools_list=True,
        # `uv run` may sync the repo env on first launch; give it time.
        client_session_timeout_seconds=60,
        tool_filter=create_static_tool_filter(allowed_tool_names=EXPOSED_TOOLS),
        require_approval={
            "always": {"tool_names": GATED_TOOLS},
            "never": {"tool_names": [t for t in EXPOSED_TOOLS if t not in GATED_TOOLS]},
        },
    )


def build_agent(server: MCPServerStdio) -> Agent:
    return Agent(
        name="closegate-recon",
        instructions=INSTRUCTIONS,
        model=MODEL,
        mcp_servers=[server],
    )


def ask_human(tool: str, arguments: str | None) -> bool:
    if os.environ.get("CLOSEGATE_AUTO_DENY") == "1" or not sys.stdin.isatty():
        return False
    print(f"\n[approval] agent wants to call {tool} with {arguments}")
    return input("[approval] allow? [y/N] ").strip().lower() in {"y", "yes"}


async def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="closegate-openai-agents-"))
    db_path = prepare_demo_db(workdir / "recon.db")
    print(f"[setup] db={db_path} actor={ACTOR_ID} model={MODEL}")

    async with build_server(db_path) as server:
        agent = build_agent(server)
        result = await Runner.run(agent, TASK, max_turns=15)
        while result.interruptions:
            state = result.to_state()
            for item in result.interruptions:
                if ask_human(item.name or "?", item.arguments):
                    state.approve(item)
                else:
                    state.reject(
                        item,
                        rejection_message=(
                            f"A human declined {item.name}. Escalate instead of retrying."
                        ),
                    )
            result = await Runner.run(agent, state, max_turns=15)
        print("\n[run] final output:")
        print(result.final_output)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
