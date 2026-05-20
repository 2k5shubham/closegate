# LangGraph + closegate: reconciliation close demo

A minimal LangGraph application that walks one reconciliation close
end-to-end by talking to the **closegate** MCP server. Useful as:

- A **template** for the [LangGraph community examples
  gallery](https://github.com/langchain-ai/langgraph/tree/main/examples).
- A **smoke test** for the closegate MCP server during local
  development — `python main.py` exercises every tool tier (T0/T1/T2)
  in sequence.
- A **starter kit** for finance teams that want to use LangGraph for
  reconciliation orchestration and need a working end-to-end example.

## What it does

1. Spawns a local closegate MCP server via `uvx closegate-engine mcp
   serve --transport stdio`.
2. Loads the bundled SaaS seed pack into a temporary SQLite database.
3. Runs the LangGraph state machine:
   - **`investigate`** node — calls `run_recon_pass` (T0) to propose
     deterministic matches.
   - **`review`** node — for each proposed match, calls
     `investigate_exception` (T0) to gather rationale.
   - **`approve`** node — calls `confirm_match` (T2) for matches above
     the policy threshold, simulating a HITL approver.
   - **`summarize`** node — calls `generate_close_summary` (T0) and
     prints the audit-ready output.
4. Tears down the MCP server and reports `pass/fail` based on whether
   every tool call returned without error.

## Run it

```bash
# Prereq: closegate-engine installed in your uv environment.
# The template uses uvx to spawn the MCP server, which installs
# closegate-engine on first run if it's not already cached.
uv sync
uv run main.py
```

Expected output (truncated):

```
[setup] spawning closegate-engine MCP server on stdio …
[setup] seeded 1,247 entries from saas pack
[investigate] run_recon_pass proposed 312 matches
[review]      gathered rationales for 312 proposed matches
[approve]     T2 confirm_match called 47 times for above-threshold matches
[summarize]   close summary: 312 confirmed, 0 exceptions, $1.24M exposure cleared
[teardown]    MCP server exited cleanly
PASS
```

## How it talks to closegate

The graph uses the [langchain-mcp-adapters](https://github.com/langchain-ai/langchain-mcp-adapters)
package to expose every closegate MCP tool as a LangChain `Tool`. The
graph is then a normal LangGraph state machine — closegate appears as
nine ordinary tools the agent can call.

```python
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

client = MultiServerMCPClient({
    "closegate": {
        "command": "uvx",
        "args": ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
        "transport": "stdio",
        "env": {
            "CLOSEGATE_ACTOR_ID": "llm:langgraph-demo",
            "CLOSEGATE_DB_PATH": str(db_path),
        },
    },
})
tools = await client.get_tools()
agent = create_react_agent(model="claude-sonnet-4-6", tools=tools)
```

Every tool call is gated by the closegate policy chokepoint — SoD
checks, materiality thresholds, and audit logging happen
**server-side**. The LangGraph orchestrator never sees the gate; if a
T2 call would violate SoD (same actor proposed + confirmed) the tool
call simply returns an error and the graph routes to an escalation
node.

## Files

| File | Purpose |
|---|---|
| `main.py` | Entry point — spawns MCP server, builds graph, runs close demo |
| `pyproject.toml` | uv project; pins closegate-engine + LangGraph |
| `.env.example` | Required env vars; copy to `.env` for production wiring |

## Going further

- Swap the seed pack: set `CLOSEGATE_SEED_PACK=acme | holdco | fintech`.
  Each pack has different SoD edge cases.
- Add real LLM rationales: replace the hard-coded `review` node with a
  Claude call that reads `investigate_exception` results and produces
  natural-language rationales for each match.
- Wire to your real GL: swap the `json_seed` adapter for one of the
  vendor adapters under `closegate_engine.ingest.vendors` (Stripe,
  Plaid, Mercury, QuickBooks, NetSuite, Codat, Merge).

## License

Apache-2.0 — same as closegate itself.
