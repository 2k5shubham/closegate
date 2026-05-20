"""LangGraph + closegate reconciliation close demo.

Spawns a local closegate MCP server, loads the SaaS seed pack into a
temporary SQLite database, and runs a four-node LangGraph state machine
that walks one reconciliation close end-to-end.

Run with::

    uv run main.py

See README.md for what each node does and how to swap in your own seed
pack / GL adapter.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent


SCRIPT = """
You are a reconciliation orchestrator. Walk one close end-to-end:

1. Call run_recon_pass to propose deterministic matches across all
   unmatched entries.
2. For each proposed match, call investigate_exception to gather
   counterparty + amount context (read-only T0).
3. For matches whose amount_usd is above $10,000, call confirm_match
   (T2). The closegate policy gate will reject any that violate
   segregation-of-duties (same actor proposed + confirmed) — if that
   happens, log the rejection and move on, do NOT retry as a
   different actor (that would defeat SoD).
4. Finally, call generate_close_summary and print the output.

Be concise. Do NOT call confirm_match on matches below threshold; let
them sit in PROPOSED for human review.
"""


async def main() -> int:
    load_dotenv()

    actor_id = os.environ.get("CLOSEGATE_ACTOR_ID", "llm:langgraph-demo")
    model = os.environ.get("CLOSEGATE_AGENT_MODEL", "claude-sonnet-4-6")
    db_path = Path(os.environ.get(
        "CLOSEGATE_DB_PATH",
        tempfile.mkdtemp(prefix="closegate-langgraph-") + "/recon.db",
    ))
    seed_pack = os.environ.get("CLOSEGATE_SEED_PACK", "saas")

    print(f"[setup] db={db_path} actor={actor_id} model={model}")

    # 1. Spawn the MCP server over stdio and bind its tools.
    client = MultiServerMCPClient({
        "closegate": {
            "command": "uvx",
            "args": ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
            "transport": "stdio",
            "env": {
                "CLOSEGATE_ACTOR_ID": actor_id,
                "CLOSEGATE_DB_PATH": str(db_path),
                "CLOSEGATE_SEED_PACK": seed_pack,
            },
        },
    })

    print("[setup] connecting to closegate MCP server …")
    tools = await client.get_tools()
    print(f"[setup] loaded {len(tools)} tools from closegate")

    # 2. Build a ReAct agent over those tools.
    llm = ChatAnthropic(model=model)
    agent = create_react_agent(llm, tools=tools)

    # 3. Run the close. The agent reads SCRIPT, calls tools, returns when done.
    print("[run] starting reconciliation close …")
    result = await agent.ainvoke({"messages": [("user", SCRIPT)]})
    final = result["messages"][-1].content
    print("\n[run] final agent message:")
    print(final)

    # 4. Cleanup.
    if db_path.parent.name.startswith("closegate-langgraph-"):
        shutil.rmtree(db_path.parent, ignore_errors=True)
    print("[teardown] done")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
