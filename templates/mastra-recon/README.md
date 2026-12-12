# Mastra + closegate: reconciliation review

A TypeScript [Mastra](https://mastra.ai) agent that reviews one
reconciliation through the **closegate** MCP server. It is the TypeScript
counterpart of the `langgraph-recon` template.

Tested with `@mastra/core` 1.89 and `@mastra/mcp` 2.13 on Node 26.

## What it does

1. Seeds a temporary SQLite database from the closegate repo's `seed/` and
   runs one recon pass as the engine.
2. Connects `MCPClient` to closegate over stdio as `llm:mastra-demo` and loads
   its tools. `listTools()` names them `closegate_<tool>`.
3. Runs a Mastra `Agent` over those tools. An Agent `beforeToolCall` hook
   asks a human before any T1/T2 tool runs. Declining returns
   `{ proceed: false, output }`, so the model gets a message instead of a
   result.

The hook is a client-side checkpoint; closegate's gate still decides every
call server-side.

## Run it

```bash
# from the repo root: the closegate server runs from this checkout
uv sync --all-packages
cd templates/mastra-recon
npm install
ANTHROPIC_API_KEY=... npm run demo    # model via CLOSEGATE_AGENT_MODEL (default anthropic/claude-opus-5-5)
npm run smoke                         # keyless: list tools + execute two through MCPClient
npm run typecheck
```

The smoke test doesn't run the agent loop. It lists tools through
`MCPClient`, then executes `generate_close_summary` and a `confirm_match`
that closegate refuses (`ACCOUNT_FORCED_HUMAN`, verbatim `rule_text`).

## How it launches closegate

See `closegate.ts`. Until `closegate-engine` and `closegate-policy` are both
on PyPI, the server runs from the checkout:

```ts
new MCPClient({
  servers: {
    closegate: {
      command: "uv",
      args: ["run", "--quiet", "--directory", REPO_ROOT,
             "closegate-engine", "mcp", "serve", "--transport", "stdio"],
      env: { ...process.env, CLOSEGATE_ACTOR_ID: "llm:mastra-demo",
             CLOSEGATE_DB_PATH: dbPath, CLOSEGATE_SEED_DIR: `${REPO_ROOT}/seed` },
    },
  },
});
```

`CLOSEGATE_MCP_LAUNCHER=uvx` switches to `uvx closegate-engine ...` once
that works. If you copy the template elsewhere, set `CLOSEGATE_REPO`.

## Files

| File | Purpose |
|---|---|
| `closegate.ts` | Server launch, demo DB preparation, tool tiers |
| `index.ts` | The agent with the approval hook |
| `smoke_test.ts` | Keyless check against the real server |
| `package.json` / `tsconfig.json` | npm project |
| `.env.example` | Environment variables |

## License

Apache-2.0, the same as closegate.
