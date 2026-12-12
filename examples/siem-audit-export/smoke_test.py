"""Smoke test for the SIEM audit export: run the CLI against a demo DB.

The unit tests live in tests/integrations/test_siem_audit_export.py (run
by the default ``uv run pytest``). This script checks the end-to-end CLI
path on a database produced by the real engine + MCP server, including
an agent refusal written through MCP.

Run from the repo root::

    uv run python examples/siem-audit-export/smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "_shared"))
from closegate_local import (  # noqa: E402
    find_forced_human_match,
    prepare_demo_db,
    server_command,
    server_env,
)


async def agent_refusal(db_path: Path, match_id: str) -> None:
    command, args = server_command()
    params = StdioServerParameters(
        command=command, args=args, env=server_env("llm:siem-smoke", db_path)
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        await session.call_tool("confirm_match", {"match_id": match_id, "rationale": "x"})


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="closegate-smoke-siem-") as tmp:
        db_path = prepare_demo_db(Path(tmp) / "recon.db")
        asyncio.run(agent_refusal(db_path, find_forced_human_match(db_path)["id"]))

        proc = subprocess.run(
            [sys.executable, str(HERE / "export_audit_jsonl.py"), "--db", str(db_path)],
            capture_output=True,
            text=True,
            check=True,
        )
    lines = proc.stdout.splitlines()
    docs = [json.loads(line) for line in lines]
    assert docs, "no events exported"
    assert proc.stderr.strip() == f"last_exported_id={docs[-1]['event']['sequence']}"
    actions = {d["event"]["action"] for d in docs}
    assert {"MATCH_PROPOSED", "APPROVAL_REQUIRED"} <= actions, actions
    refusal = next(d for d in docs if d["user"]["id"] == "llm:siem-smoke")
    assert refusal["rule"]["name"] == "ACCOUNT_FORCED_HUMAN", refusal
    print(f"[ok] exported {len(docs)} audit events as JSON Lines; actions: {sorted(actions)}")
    print("[ok] agent refusal event:")
    print("     " + json.dumps({k: refusal[k] for k in ("@timestamp", "event", "user", "rule")}))
    print("PASS siem-audit-export")
    return 0


if __name__ == "__main__":
    sys.exit(main())
