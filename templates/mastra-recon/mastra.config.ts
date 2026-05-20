import { Mastra } from "@mastra/core";
import { MCPConfiguration } from "@mastra/mcp";

/**
 * Mastra app config — registers the closegate MCP server so any agent or
 * workflow in this app can call its tools. `index.ts` imports `mastra` from
 * here and runs the reconciliation workflow.
 */

export const mcp = new MCPConfiguration({
  servers: {
    closegate: {
      command: "uvx",
      args: ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
      env: {
        CLOSEGATE_ACTOR_ID: process.env.CLOSEGATE_ACTOR_ID ?? "llm:mastra-demo",
        CLOSEGATE_DB_PATH:
          process.env.CLOSEGATE_DB_PATH ?? "/tmp/closegate-mastra-demo.db",
        CLOSEGATE_SEED_PACK: process.env.CLOSEGATE_SEED_PACK ?? "saas",
      },
    },
  },
});

export const mastra = new Mastra({
  // Agents / workflows are registered at runtime in index.ts so the script
  // can await `mcp.getTools()` before instantiating the agent.
});
