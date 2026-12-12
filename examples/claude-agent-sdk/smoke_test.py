"""Keyless smoke test for the Claude Agent SDK example.

What it exercises, with no API key and no model call:

1. ``ClaudeSDKClient`` starts the bundled Claude Code CLI with the exact
   options from ``agent.build_options`` (``mcp_servers``, ``strict_mcp_config``,
   ``allowed_tools``, ``can_use_tool``). The CLI spawns the real closegate
   stdio server; ``get_mcp_status()`` must report it ``connected`` with the
   expected tools.
2. The same server config is driven directly with the MCP Python client
   (the model would normally do this): a read-only call succeeds, and an
   ``llm:`` actor confirming a match on an always-human account gets the
   ``requires_human_approval`` envelope with verbatim ``rule_text``.
3. The ``can_use_tool`` callback routes T2 calls to a human (denies when
   none is attached) and lets T0 through.

The CLI is pointed at an empty, throwaway config dir so it does not pick
up the developer's own settings or credentials.

Run::

    uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from claude_agent_sdk import ClaudeSDKClient, PermissionResultAllow, PermissionResultDeny
from claude_agent_sdk.types import ToolPermissionContext
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "_shared"))

import agent  # noqa: E402
from closegate_local import (  # noqa: E402
    CORE_TOOLS,
    find_forced_human_match,
    prepare_demo_db,
)


async def check_cli_sees_closegate(db_path: Path, config_dir: Path) -> None:
    options = agent.build_options(db_path)
    options.env = {"CLAUDE_CONFIG_DIR": str(config_dir)}
    options.setting_sources = []
    async with ClaudeSDKClient(options=options) as client:
        status = None
        for _ in range(60):  # the server may still be starting ("pending")
            status = await client.get_mcp_status()
            server = next(s for s in status["mcpServers"] if s["name"] == "closegate")
            if server["status"] != "pending":
                break
            await asyncio.sleep(0.5)
        assert server["status"] == "connected", server
        names = {t["name"] for t in server.get("tools", [])}
        missing = CORE_TOOLS - names
        assert not missing, f"CLI did not list {missing}"
        print(
            f"[ok] Claude Code CLI connected to closegate "
            f"({server.get('serverInfo', {}).get('name')}), {len(names)} tools listed"
        )


async def check_tool_calls(db_path: Path) -> None:
    cfg = agent.build_options(db_path).mcp_servers["closegate"]
    params = StdioServerParameters(command=cfg["command"], args=cfg["args"], env=cfg["env"])
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        summary = await session.call_tool("generate_close_summary", {})
        assert not summary.is_error, summary
        body = json.loads(summary.content[0].text)
        print(f"[ok] generate_close_summary: {body['narrative']}")

        forced = find_forced_human_match(db_path)
        refusal = await session.call_tool(
            "confirm_match", {"match_id": forced["id"], "rationale": "agent thinks it matches"}
        )
        env = json.loads(refusal.content[0].text)
        assert env.get("requires_human_approval") is True, env
        pv = env["policy_violation"]
        assert pv["reason"] == "ACCOUNT_FORCED_HUMAN", pv
        assert "always require human review" in pv["rule_text"], pv
        print(f"[ok] confirm_match as {agent.ACTOR_ID} refused: {pv['reason']}")
        print(f"     rule_text: {pv['rule_text']}")
        print(f"     rule_source: {pv['rule_source']}")


async def check_permission_callback() -> None:
    os.environ["CLOSEGATE_AUTO_DENY"] = "1"
    ctx = ToolPermissionContext(tool_use_id="toolu_smoke")
    t0 = await agent.route_to_human(agent.mcp_tool_name("generate_close_summary"), {}, ctx)
    t2 = await agent.route_to_human(agent.mcp_tool_name("confirm_match"), {"match_id": "x"}, ctx)
    other = await agent.route_to_human("Bash", {"command": "ls"}, ctx)
    assert isinstance(t0, PermissionResultAllow)
    assert isinstance(t2, PermissionResultDeny) and "T2" in t2.message
    assert isinstance(other, PermissionResultDeny)
    print("[ok] can_use_tool: T0 allowed, T2 routed to human (denied: none attached), Bash denied")


async def main() -> int:
    with tempfile.TemporaryDirectory(prefix="closegate-smoke-claude-") as tmp:
        tmp_path = Path(tmp)
        db_path = prepare_demo_db(tmp_path / "recon.db")
        config_dir = tmp_path / "claude-config"
        config_dir.mkdir()
        await check_cli_sees_closegate(db_path, config_dir)
        await check_tool_calls(db_path)
        await check_permission_callback()
    print("PASS claude-agent-sdk")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
