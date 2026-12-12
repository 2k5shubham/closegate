"""CrewAI + closegate through crewai-tools' MCPServerAdapter (stdio).

``MCPServerAdapter`` spawns the closegate MCP server and turns its tools
into CrewAI tools. A ``before_tool_call`` hook asks a human at the
terminal before any T1/T2 closegate tool runs; returning ``False`` from
the hook blocks the call.

The hook is a client-side checkpoint. closegate still runs every call
through its policy gate under the agent's identity (``llm:crewai-agent``)
and answers refusals with a ``policy_violation`` envelope carrying
verbatim ``rule_text``.

Run (needs OPENAI_API_KEY, or set CREWAI_LLM to another provider's model)::

    uv run --project examples/crewai python examples/crewai/agent.py

Set ``CLOSEGATE_AUTO_DENY=1`` to block every gated call without prompting.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from crewai import Agent, Crew, Task
from crewai.hooks import ToolCallHookContext, before_tool_call
from crewai_tools import MCPServerAdapter

from mcp import StdioServerParameters

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
from closegate_local import (  # noqa: E402
    TOOL_TIERS,
    prepare_demo_db,
    server_command,
    server_env,
)

ACTOR_ID = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:crewai-agent")
LLM = os.environ.get("CREWAI_LLM", "gpt-4.1")

EXPOSED_TOOLS = sorted(t for t in TOOL_TIERS if t != "run_recon_pass")
GATED_TOOLS = sorted(t for t in EXPOSED_TOOLS if TOOL_TIERS[t] != "T0")


def terminal_approver(context: ToolCallHookContext) -> bool:
    """Ask the operator at the terminal; deny when nobody is attached."""
    if os.environ.get("CLOSEGATE_AUTO_DENY") == "1" or not sys.stdin.isatty():
        return False
    answer = context.request_human_input(
        prompt=f"Agent wants to call {context.tool_name} with {context.tool_input}",
        default_message="Type 'approve' to allow, anything else to block:",
    )
    return answer.lower() == "approve"


# Swap this out to route approvals elsewhere (ticketing, chat, a queue).
APPROVER = terminal_approver


@before_tool_call(tools=GATED_TOOLS)
def require_human(context: ToolCallHookContext) -> bool | None:
    """Block T1/T2 closegate calls unless APPROVER says yes (False blocks the call)."""
    return None if APPROVER(context) else False


def server_params(db_path: Path, *, actor_id: str = ACTOR_ID) -> StdioServerParameters:
    command, args = server_command()
    return StdioServerParameters(command=command, args=args, env=server_env(actor_id, db_path))


def build_crew(tools, llm=LLM) -> Crew:
    reviewer = Agent(
        role="Reconciliation reviewer",
        goal="Review the month-end bank reconciliation through closegate without breaking policy.",
        backstory=(
            "You work through the closegate tools. closegate enforces policy server-side; "
            "when it returns policy_violation or requires_human_approval you quote rule_text "
            "and rule_source verbatim and escalate to human:controller instead of retrying."
        ),
        tools=tools,
        llm=llm,
        verbose=False,
    )
    review = Task(
        description=(
            "1. Call generate_close_summary and report the counts by state.\n"
            "2. Call query_audit with event_type='APPROVAL_REQUIRED' and limit=3, pick one "
            "match id and call confirm_match with a one-line rationale.\n"
            "3. Report what closegate allowed and refused."
        ),
        expected_output="A short report quoting any closegate rule_text verbatim.",
        agent=reviewer,
    )
    return Crew(agents=[reviewer], tasks=[review])


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="closegate-crewai-"))
    db_path = prepare_demo_db(workdir / "recon.db")
    print(f"[setup] db={db_path} actor={ACTOR_ID} llm={LLM}")

    with MCPServerAdapter(server_params(db_path), *EXPOSED_TOOLS, connect_timeout=60) as tools:
        print(f"[setup] loaded {len(tools)} closegate tools")
        result = build_crew(tools).kickoff()
    print("\n[run] result:")
    print(result.raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
