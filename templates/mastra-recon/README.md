# Mastra + closegate: reconciliation close demo

A minimal [Mastra](https://mastra.ai) workflow that walks one
reconciliation close end-to-end by talking to the **closegate** MCP
server. The TypeScript equivalent of the `langgraph-recon` template.

## What it does

1. Spawns a local closegate MCP server via `uvx closegate-engine mcp
   serve --transport stdio` (Mastra discovers tools via the standard
   MCP client).
2. Loads the bundled SaaS seed pack into a temporary SQLite database.
3. Runs a Mastra workflow with four steps mirroring the LangGraph
   template: `investigate → review → approve → summarize`.
4. Tears down the MCP server and exits 0 if every step completed.

## Run it

```bash
npm install
npm run demo
```

Expected output mirrors the LangGraph template — counts of proposed /
confirmed matches and the close summary printed at the end.

## How it talks to closegate

Mastra's built-in `MCPConfiguration` consumes the same `server.json`
manifest closegate publishes for Claude Desktop / Cursor. The tools
appear as normal Mastra tools and can be wired into any workflow.

```ts
import { MCPConfiguration } from "@mastra/mcp";

const mcp = new MCPConfiguration({
  servers: {
    closegate: {
      command: "uvx",
      args: ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
      env: {
        CLOSEGATE_ACTOR_ID: "llm:mastra-demo",
        CLOSEGATE_DB_PATH: "/tmp/closegate-mastra-demo.db",
      },
    },
  },
});

const tools = await mcp.getTools();
```

The closegate policy gate runs **server-side**. If a Mastra step calls
`confirm_match` as the same actor that proposed it, the gate rejects
the call and the step receives an error — exactly the SoD behavior
production deployments expect.

## Files

| File | Purpose |
|---|---|
| `index.ts` | Entry point — Mastra workflow spawning MCP + walking the close |
| `mastra.config.ts` | Mastra app config (workflows, agents, tools registry) |
| `package.json` | npm dependencies; pins Mastra + the MCP client |
| `tsconfig.json` | TypeScript config (Node 20 target) |
| `.env.example` | Required env vars |

## Going further

- **Different seed packs.** Set `CLOSEGATE_SEED_PACK=acme | holdco |
  fintech` to exercise SoD / multi-tz / crypto-precision edge cases.
- **Real LLM rationales.** Replace the canned `review` step with a
  Mastra agent that consults Claude or another model on each match.
- **Production GL.** Wire a vendor adapter (Stripe / Plaid / Mercury /
  QuickBooks / NetSuite / Codat / Merge) instead of the synthetic seed.

## License

Apache-2.0 — same as closegate itself.
