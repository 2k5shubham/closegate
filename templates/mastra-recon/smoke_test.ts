/**
 * Keyless smoke test for the Mastra template.
 *
 * Connects MCPClient to the real closegate stdio server, checks the tool
 * list, then executes two tools exactly as the agent runtime would (the
 * model is the only piece not exercised): a read-only summary, and an
 * `llm:` actor confirming a match on an always-human account, which
 * closegate must refuse with the verbatim rule text.
 *
 *     npm install && npm run smoke
 */

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { REPO_ROOT, TOOL_TIERS, closegateMcp, prepareDemoDb, toolKey } from "./closegate.ts";

const ACTOR_ID = "llm:mastra-smoke";

/** closegate tools return one JSON text block; unwrap whichever shape execute() gives. */
function unwrap(result: any): any {
  if (result?.structuredContent) return result.structuredContent;
  if (Array.isArray(result?.content)) return JSON.parse(result.content[0].text);
  return result;
}

function forcedHumanMatch(dbPath: string): string {
  const out = execFileSync("uv", [
    "run", "--quiet", "--directory", REPO_ROOT, "python", "-c",
    "import sqlite3,sys;print(sqlite3.connect(sys.argv[1]).execute(" +
      "\"SELECT m.id FROM matches m JOIN entries e ON e.entry_id=m.gl_entry_id " +
      "WHERE m.state='PROPOSED_MATCH' AND e.account_code='1030' ORDER BY m.id LIMIT 1\"" +
      ").fetchone()[0])",
    dbPath,
  ]);
  return out.toString().trim();
}

const dir = mkdtempSync(join(tmpdir(), "closegate-smoke-mastra-"));
const dbPath = join(dir, "recon.db");
prepareDemoDb(dbPath);
const mcp = closegateMcp(ACTOR_ID, dbPath);
try {
  const tools = await mcp.listTools();
  for (const tool of Object.keys(TOOL_TIERS)) {
    assert.ok(tools[toolKey(tool)], `missing ${toolKey(tool)}`);
  }
  console.log(`[ok] MCPClient listed ${Object.keys(tools).length} closegate tools`);

  const summary = unwrap(await tools[toolKey("generate_close_summary")].execute!({}, {} as any));
  console.log(`[ok] generate_close_summary: ${summary.narrative}`);

  const matchId = forcedHumanMatch(dbPath);
  const envelope = unwrap(
    await tools[toolKey("confirm_match")].execute!(
      { match_id: matchId, rationale: "amounts agree" }, {} as any,
    ),
  );
  assert.equal(envelope.requires_human_approval, true, JSON.stringify(envelope));
  assert.equal(envelope.policy_violation.reason, "ACCOUNT_FORCED_HUMAN");
  console.log(`[ok] confirm_match as ${ACTOR_ID} refused: ${envelope.policy_violation.reason}`);
  console.log(`     rule_text: ${envelope.policy_violation.rule_text}`);
  console.log("PASS mastra-recon");
} finally {
  await mcp.disconnect();
  rmSync(dir, { recursive: true, force: true });
}
