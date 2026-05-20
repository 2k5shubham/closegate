/**
 * Mastra + closegate reconciliation close demo.
 *
 * Connects to the local closegate MCP server, loads its tools, and runs a
 * Claude-powered agent that walks one close end-to-end. Mirrors the LangGraph
 * template's behavior in TypeScript form.
 *
 * Run with::
 *
 *     npm install
 *     npm run demo
 */

import "dotenv/config";
import { Agent } from "@mastra/core/agent";
import { anthropic } from "@ai-sdk/anthropic";

import { mcp } from "./mastra.config.ts";

const SCRIPT = `
You are a reconciliation orchestrator. Walk one close end-to-end:

1. Call run_recon_pass to propose deterministic matches across all
   unmatched entries.
2. For each proposed match, call investigate_exception to gather
   counterparty + amount context (read-only T0).
3. For matches whose amount_usd is above $10,000, call confirm_match
   (T2). The closegate policy gate will reject any that violate
   segregation-of-duties (same actor proposed + confirmed) — log the
   rejection and move on. Do NOT retry as a different actor; that would
   defeat SoD.
4. Finally, call generate_close_summary and print the output.

Be concise. Do NOT call confirm_match on matches below threshold; let
them sit in PROPOSED for human review.
`;

async function main(): Promise<number> {
  const model =
    process.env.CLOSEGATE_AGENT_MODEL ?? "claude-sonnet-4-6";
  const dbPath =
    process.env.CLOSEGATE_DB_PATH ?? "/tmp/closegate-mastra-demo.db";

  console.log(`[setup] db=${dbPath} model=${model}`);
  console.log("[setup] connecting to closegate MCP server …");

  const tools = await mcp.getTools();
  console.log(`[setup] loaded ${Object.keys(tools).length} tools from closegate`);

  const agent = new Agent({
    name: "closegate-recon-demo",
    instructions:
      "You orchestrate one reconciliation close. The closegate MCP " +
      "server enforces policy + SoD. Be concise.",
    model: anthropic(model),
    tools,
  });

  console.log("[run] starting reconciliation close …");
  const result = await agent.generate(SCRIPT, {
    maxSteps: 30,
  });

  console.log("\n[run] final agent message:");
  console.log(result.text);

  await mcp.disconnect();
  console.log("[teardown] done");
  return 0;
}

main().then(
  (code) => process.exit(code),
  (err) => {
    console.error(err);
    process.exit(1);
  },
);
