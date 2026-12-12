"""Shared helpers for the closegate integration examples.

Every example in ``examples/`` talks to a *real* closegate MCP server
spawned over stdio. This module centralises the three things each
example needs:

1. **How to launch the server.** Today the server runs from a local
   checkout of this repository (``uv run --directory <repo>
   closegate-engine ...``). The ``closegate-engine`` release on PyPI is
   not installable on its own yet because its ``closegate-policy``
   dependency is not published; once it is, the launch command becomes
   ``uvx closegate-engine mcp serve --transport stdio``. Set
   ``CLOSEGATE_MCP_LAUNCHER=uvx`` to switch to that form.
2. **A demo database.** :func:`prepare_demo_db` seeds a fresh SQLite DB
   from ``seed/`` and runs one deterministic recon pass as the engine
   actor (``engine:v1``), so there are proposed matches for an agent to
   act on. ``run_recon_pass`` over MCP requires an ``engine:`` actor,
   which is why the pass runs through the operator CLI here.
3. **Known-interesting matches.** :func:`find_forced_human_match` returns
   a proposed match on an account the policy always routes to a human
   (account 1030 in the bundled spec), which is what the smoke tests use
   to demonstrate a deterministic policy refusal.

Identity is never a tool argument: the server reads it from
``CLOSEGATE_ACTOR_ID`` (stdio) or the ``X-Actor-Id`` header (HTTP).
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from pathlib import Path

REPO_ROOT = Path(os.environ.get("CLOSEGATE_REPO", Path(__file__).resolve().parents[2])).resolve()
SEED_DIR = Path(os.environ.get("CLOSEGATE_SEED_DIR", REPO_ROOT / "seed")).resolve()

# Tools the reconciliation MCP server is expected to expose. The AP
# three-way-match tools (ap_*) are also registered; examples only rely on
# these core ones.
CORE_TOOLS = frozenset(
    {
        "run_recon_pass",
        "propose_match",
        "confirm_match",
        "reject_match",
        "flag_exception",
        "investigate_exception",
        "query_audit",
        "generate_close_summary",
        "escalate_match",
        "list_pending_escalations",
        "resolve_escalation",
    }
)

# Tier of each recon tool, as registered in closegate_engine.mcp_server.tools.
# T0 = read-only, T1 = reversible mutation, T2 = gated (may need HITL).
TOOL_TIERS = {
    "run_recon_pass": "T0",
    "propose_match": "T0",
    "investigate_exception": "T0",
    "generate_close_summary": "T0",
    "list_pending_escalations": "T0",
    "query_audit": "T0",
    "reject_match": "T1",
    "flag_exception": "T1",
    "escalate_match": "T1",
    "resolve_escalation": "T1",
    "confirm_match": "T2",
}


def server_command() -> tuple[str, list[str]]:
    """Return ``(command, args)`` that start the closegate MCP server on stdio."""
    if os.environ.get("CLOSEGATE_MCP_LAUNCHER") == "uvx":
        # Works once closegate-engine and closegate-policy are both on PyPI.
        return "uvx", ["closegate-engine", "mcp", "serve", "--transport", "stdio"]
    return "uv", [
        "run",
        "--quiet",
        "--directory",
        str(REPO_ROOT),
        "closegate-engine",
        "mcp",
        "serve",
        "--transport",
        "stdio",
    ]


def server_env(actor_id: str, db_path: Path | str) -> dict[str, str]:
    """Environment for the server subprocess.

    Includes PATH/HOME so ``uv`` can be found and can use its cache, and
    drops ``VIRTUAL_ENV`` so the nested ``uv run`` uses the repo's own
    environment rather than the example's.
    """
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env.update(
        {
            "CLOSEGATE_ACTOR_ID": actor_id,
            "CLOSEGATE_DB_PATH": str(db_path),
            "CLOSEGATE_SEED_DIR": str(SEED_DIR),
        }
    )
    return env


def engine_cli(*args: str, db_path: Path | str) -> str:
    """Run ``closegate-engine <args>`` from the local checkout; return stdout."""
    env = server_env("engine:v1", db_path)
    proc = subprocess.run(
        ["uv", "run", "--quiet", "--directory", str(REPO_ROOT), "closegate-engine", *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"closegate-engine {' '.join(args)} failed ({proc.returncode}):\n"
            f"{proc.stdout}\n{proc.stderr}"
        )
    return proc.stdout


def prepare_demo_db(db_path: Path | str) -> Path:
    """Seed a fresh DB and run one engine recon pass. Returns the DB path."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine_cli("seed", db_path=db_path)
    engine_cli("recon", db_path=db_path)
    return db_path


def find_forced_human_match(db_path: Path | str, account_code: str = "1030") -> dict:
    """Return one PROPOSED_MATCH whose GL entry sits on an always-human account."""
    cx = sqlite3.connect(db_path)
    cx.row_factory = sqlite3.Row
    try:
        row = cx.execute(
            "SELECT m.id, m.amount_usd, e.account_code FROM matches m "
            "JOIN entries e ON e.entry_id = m.gl_entry_id "
            "WHERE m.state = 'PROPOSED_MATCH' AND e.account_code = ? "
            "ORDER BY m.id LIMIT 1",
            (account_code,),
        ).fetchone()
    finally:
        cx.close()
    if row is None:
        raise LookupError(f"no PROPOSED_MATCH on account {account_code} in {db_path}")
    return dict(row)


def parse_tool_json(text: str) -> dict:
    """closegate tools return a JSON object; MCP adapters hand it back as text."""
    return json.loads(text)
