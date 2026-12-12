/**
 * closegate wiring for the Mastra template: how to launch the MCP server,
 * how to prepare a demo database, and which tools are gated.
 *
 * The server runs from a local checkout of the closegate repo
 * (`uv run --directory <repo> closegate-engine mcp serve --transport stdio`).
 * `closegate-engine` on PyPI is not installable on its own yet (its
 * `closegate-policy` dependency is unpublished); once it is, set
 * CLOSEGATE_MCP_LAUNCHER=uvx to launch with `uvx closegate-engine ...`.
 */

import { execFileSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { MCPClient } from "@mastra/mcp";

export const REPO_ROOT = resolve(
  process.env.CLOSEGATE_REPO ?? resolve(dirname(fileURLToPath(import.meta.url)), "../.."),
);
const SEED_DIR = process.env.CLOSEGATE_SEED_DIR ?? resolve(REPO_ROOT, "seed");

/** Tier of each reconciliation tool (closegate_engine.mcp_server.tools). */
export const TOOL_TIERS: Record<string, "T0" | "T1" | "T2"> = {
  propose_match: "T0",
  investigate_exception: "T0",
  generate_close_summary: "T0",
  list_pending_escalations: "T0",
  query_audit: "T0",
  reject_match: "T1",
  flag_exception: "T1",
  escalate_match: "T1",
  resolve_escalation: "T1",
  confirm_match: "T2",
};

/** MCPClient.listTools() namespaces tools as `<server>_<tool>`. */
export const toolKey = (tool: string) => `closegate_${tool}`;

export const GATED_TOOLS = new Set(
  Object.entries(TOOL_TIERS)
    .filter(([, tier]) => tier !== "T0")
    .map(([tool]) => toolKey(tool)),
);

function serverCommand(): { command: string; args: string[] } {
  const serve = ["closegate-engine", "mcp", "serve", "--transport", "stdio"];
  if (process.env.CLOSEGATE_MCP_LAUNCHER === "uvx") return { command: "uvx", args: serve };
  return { command: "uv", args: ["run", "--quiet", "--directory", REPO_ROOT, ...serve] };
}

function serverEnv(actorId: string, dbPath: string): Record<string, string> {
  const env: Record<string, string> = {};
  for (const [k, v] of Object.entries(process.env)) {
    if (v !== undefined && k !== "VIRTUAL_ENV") env[k] = v;
  }
  return {
    ...env,
    CLOSEGATE_ACTOR_ID: actorId, // identity is bound by the transport, never a tool arg
    CLOSEGATE_DB_PATH: dbPath,
    CLOSEGATE_SEED_DIR: SEED_DIR,
  };
}

/** Seed a fresh DB and run one deterministic recon pass as the engine. */
export function prepareDemoDb(dbPath: string): void {
  for (const step of ["seed", "recon"]) {
    execFileSync(
      "uv",
      ["run", "--quiet", "--directory", REPO_ROOT, "closegate-engine", step],
      { env: serverEnv("engine:v1", dbPath), stdio: ["ignore", "ignore", "inherit"] },
    );
  }
}

export function closegateMcp(actorId: string, dbPath: string): MCPClient {
  const { command, args } = serverCommand();
  return new MCPClient({
    id: `closegate-${actorId}`,
    servers: {
      closegate: { command, args, env: serverEnv(actorId, dbPath) },
    },
    timeout: 60_000,
  });
}
