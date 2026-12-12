/**
 * Mastra + closegate: reconciliation review with a human gate on T1/T2 tools.
 *
 * Connects to the closegate MCP server (stdio, local checkout), loads its
 * tools with MCPClient, and runs a Mastra Agent over them. A
 * `beforeToolCall` hook asks a human at the terminal before any gated
 * closegate tool runs; declining returns a message to the model instead.
 *
 * The hook is a client-side checkpoint. closegate still runs every call
 * through its policy gate under the agent's identity (`llm:mastra-demo`)
 * and answers refusals with a `policy_violation` envelope carrying
 * verbatim `rule_text`.
 *
 * Run (needs ANTHROPIC_API_KEY):
 *
 *     npm install && npm run demo
 */

import "dotenv/config";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline/promises";

import { Agent } from "@mastra/core/agent";

import { GATED_TOOLS, closegateMcp, prepareDemoDb } from "./closegate.ts";

const ACTOR_ID = process.env.CLOSEGATE_ACTOR_ID ?? "llm:mastra-demo";
const MODEL = process.env.CLOSEGATE_AGENT_MODEL ?? "anthropic/claude-opus-5-5";

const TASK = `
Review this month's reconciliation:
1. Call generate_close_summary and report the counts by state.
2. Call query_audit with event_type="APPROVAL_REQUIRED" and limit=3, pick one
   match id and call confirm_match with a one-line rationale.
3. If closegate returns policy_violation or requires_human_approval, quote
   rule_text verbatim, do not retry, and escalate the match to
   human:controller with escalate_match.
Finish with a short summary.
`;

async function askHuman(toolName: string, input: unknown): Promise<boolean> {
  if (process.env.CLOSEGATE_AUTO_DENY === "1" || !process.stdin.isTTY) return false;
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = await rl.question(`\n[approval] ${toolName} ${JSON.stringify(input)}\nallow? [y/N] `);
    return ["y", "yes"].includes(answer.trim().toLowerCase());
  } finally {
    rl.close();
  }
}

async function main(): Promise<number> {
  const dbPath = join(mkdtempSync(join(tmpdir(), "closegate-mastra-")), "recon.db");
  prepareDemoDb(dbPath);
  console.log(`[setup] db=${dbPath} actor=${ACTOR_ID} model=${MODEL}`);

  const mcp = closegateMcp(ACTOR_ID, dbPath);
  try {
    const tools = await mcp.listTools();
    console.log(`[setup] loaded ${Object.keys(tools).length} tools from closegate`);

    const agent = new Agent({
      id: "closegate-recon",
      name: "closegate-recon",
      instructions:
        "You are a finance operations agent. closegate enforces policy server-side; " +
        "when it refuses, quote rule_text and rule_source verbatim.",
      model: MODEL,
      tools,
      hooks: {
        beforeToolCall: async ({ toolName, input }) => {
          if (!GATED_TOOLS.has(toolName)) return;
          if (await askHuman(toolName, input)) return;
          return {
            proceed: false,
            output: `A human declined ${toolName}. Escalate instead of retrying.`,
          };
        },
      },
    });

    const result = await agent.generate(TASK, { maxSteps: 12 });
    console.log("\n[run] final agent message:");
    console.log(result.text);
  } finally {
    await mcp.disconnect();
  }
  return 0;
}

main().then(
  (code) => process.exit(code),
  (err) => {
    console.error(err);
    process.exit(1);
  },
);
