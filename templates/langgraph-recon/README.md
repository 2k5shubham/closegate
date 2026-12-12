# LangGraph + closegate: reconciliation review

A small LangGraph application that reviews one reconciliation through the
**closegate** MCP server, with a human approving gated tool calls.

Tested with `langchain-mcp-adapters` 0.3.2, `langchain` 1.6, `langgraph` 1.3.3
and `langchain-anthropic` 1.9.

## What it does

1. Seeds a temporary SQLite database from the closegate repo's `seed/` and
   runs one deterministic recon pass as the engine (`engine:v1`). The
   `run_recon_pass` tool only accepts engine actors.
2. Loads every closegate tool through `MultiServerMCPClient`, spawning the
   server over stdio as `llm:langgraph-demo`.
3. Builds the agent with `langchain.agents.create_agent` (it runs on
   LangGraph) and `HumanInTheLoopMiddleware`. Each T1/T2 closegate tool
   (confirm, reject, flag, escalate, resolve) pauses the graph with an
   interrupt, and resumes with `Command(resume={"decisions": [...]})`.
4. Asks the agent to summarise the close, find a match the engine couldn't
   auto-confirm, and try to confirm it.

The interrupt is a client-side checkpoint. closegate still evaluates every
call server-side under `llm:langgraph-demo`. For example, a match on account
1030 comes back as `requires_human_approval` with the verbatim `rule_text`,
even after the operator approved the call in the graph.

## Run it

From the repository root:

```bash
uv sync --all-packages                      # the closegate server runs from this checkout
export ANTHROPIC_API_KEY=...                 # or set CLOSEGATE_AGENT_MODEL to another provider
uv run --project templates/langgraph-recon python templates/langgraph-recon/main.py
```

Keyless smoke test (the real graph and server, with a scripted chat model):

```bash
uv run --project templates/langgraph-recon python templates/langgraph-recon/smoke_test.py
```

## How it launches closegate

`closegate-engine` on PyPI can't be installed on its own yet (its
`closegate-policy` dependency isn't published), so the template starts the
server from your checkout:

```python
client = MultiServerMCPClient({
    "closegate": {
        "transport": "stdio",
        "command": "uv",
        "args": ["run", "--quiet", "--directory", "/path/to/closegate",
                 "closegate-engine", "mcp", "serve", "--transport", "stdio"],
        "env": {"CLOSEGATE_ACTOR_ID": "llm:langgraph-demo",
                "CLOSEGATE_DB_PATH": "/tmp/recon.db",
                "CLOSEGATE_SEED_DIR": "/path/to/closegate/seed", "PATH": "..."},
    },
})
tools = await client.get_tools()
```

When both packages are on PyPI, `uvx closegate-engine mcp serve --transport stdio`
will work instead (`CLOSEGATE_MCP_LAUNCHER=uvx`). If you copy the template
out of the repo, set `CLOSEGATE_REPO` to your checkout.

## Files

| File | Purpose |
|---|---|
| `main.py` | Builds the MCP client, agent and HITL middleware; runs the review |
| `smoke_test.py` | Keyless end-to-end check |
| `pyproject.toml` | Template dependencies (kept out of the closegate workspace) |
| `.env.example` | Environment variables |

## License

Apache-2.0, the same as closegate.
