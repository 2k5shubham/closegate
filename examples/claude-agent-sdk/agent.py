"""Claude Agent SDK + closegate: a reconciliation reviewer with human routing.

The agent gets closegate as an MCP server (``mcp_servers``). Read-only
tools (T0) are pre-approved via ``allowed_tools``; every other closegate
tool falls through to the ``can_use_tool`` callback, which asks a human
at the terminal before a T1/T2 call is sent.

The callback is a client-side courtesy, not the control. Whatever the
operator answers, the closegate server still runs every call through its
policy gate under the agent's own identity (``llm:claude-agent``), so an
``llm:`` actor can never confirm a match on an always-human account, and
cannot confirm a match it proposed itself. Those refusals come back as a
``policy_violation`` envelope carrying the verbatim rule text.

Run (needs ANTHROPIC_API_KEY, or a logged-in Claude Code install)::

    uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/agent.py

Set ``CLOSEGATE_AUTO_DENY=1`` to deny every non-read-only call without
prompting (useful in CI or unattended runs).
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    TextBlock,
    ToolPermissionContext,
)
from claude_agent_sdk.types import CanUseToolShadowedWarning

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_shared"))
from closegate_local import (  # noqa: E402
    TOOL_TIERS,
    prepare_demo_db,
    server_command,
    server_env,
)

SERVER_NAME = "closegate"
ACTOR_ID = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:claude-agent")


def mcp_tool_name(tool: str) -> str:
    """Claude Code namespaces MCP tools as ``mcp__<server>__<tool>``."""
    return f"mcp__{SERVER_NAME}__{tool}"


READ_ONLY_TOOLS = sorted(t for t, tier in TOOL_TIERS.items() if tier == "T0")

# Pre-approving the read-only tools means can_use_tool is (deliberately) not
# consulted for them; the SDK warns about that shadowing on connect.
warnings.filterwarnings("ignore", category=CanUseToolShadowedWarning)

PROMPT = """\
You are reviewing this month's bank reconciliation through the closegate tools.

1. Call generate_close_summary and report the counts by state.
2. Read recon://matches/PROPOSED_MATCH if you need match ids, then pick ONE
   proposed match and call confirm_match on it with a short rationale.
3. If closegate answers with policy_violation or requires_human_approval,
   quote rule_text verbatim, do not retry under another identity, and call
   escalate_match with escalated_to="human:controller" instead.
Finish with a two-sentence summary.
"""


async def route_to_human(
    tool_name: str, tool_input: dict[str, Any], context: ToolPermissionContext
) -> PermissionResultAllow | PermissionResultDeny:
    """``can_use_tool`` callback: T1/T2 closegate calls need a human's OK.

    Read-only closegate tools never reach this callback (they are in
    ``allowed_tools``). Anything outside closegate is denied outright.
    """
    prefix = f"mcp__{SERVER_NAME}__"
    if not tool_name.startswith(prefix):
        return PermissionResultDeny(message=f"{tool_name} is not available to this agent.")

    tool = tool_name.removeprefix(prefix)
    tier = TOOL_TIERS.get(tool, "T2")  # unknown closegate tools: treat as gated
    if tier == "T0":
        return PermissionResultAllow()

    if os.environ.get("CLOSEGATE_AUTO_DENY") == "1" or not sys.stdin.isatty():
        return PermissionResultDeny(
            message=(
                f"{tool} is a {tier} closegate action and no human operator is "
                "attached. Escalate instead of retrying."
            )
        )

    print(f"\n[approval] agent wants to call {tool} ({tier}) with {tool_input}")
    answer = await asyncio.to_thread(input, "[approval] allow? [y/N] ")
    if answer.strip().lower() in {"y", "yes"}:
        return PermissionResultAllow()
    return PermissionResultDeny(message=f"Operator declined {tool}. Escalate instead.")


def build_options(db_path: Path, *, actor_id: str = ACTOR_ID) -> ClaudeAgentOptions:
    command, args = server_command()
    return ClaudeAgentOptions(
        mcp_servers={
            SERVER_NAME: {
                "type": "stdio",
                "command": command,
                "args": args,
                "env": server_env(actor_id, db_path),
            }
        },
        # Only the servers configured here; ignore user/project .mcp.json.
        strict_mcp_config=True,
        # No built-in tools (Bash, Read, Edit, ...): this agent only touches closegate.
        tools=[],
        # Read-only closegate tools run without asking.
        allowed_tools=[mcp_tool_name(t) for t in READ_ONLY_TOOLS],
        # Everything else is routed through the human callback above.
        can_use_tool=route_to_human,
        system_prompt=(
            "You are a finance operations agent. closegate enforces policy server-side; "
            "when it refuses, quote rule_text and rule_source verbatim."
        ),
        max_turns=12,
    )


async def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="closegate-claude-sdk-"))
    db_path = prepare_demo_db(workdir / "recon.db")
    print(f"[setup] db={db_path} actor={ACTOR_ID}")

    async with ClaudeSDKClient(options=build_options(db_path)) as client:
        await client.query(PROMPT)
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        print(block.text)
            elif isinstance(message, ResultMessage):
                print(f"\n[done] turns={message.num_turns} cost_usd={message.total_cost_usd}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
