---
title: Use closegate with Mastra (TypeScript)
description: Load closegate's MCP tools with @mastra/mcp's MCPClient and gate T1/T2 tools with a Mastra Agent beforeToolCall hook.
---

# Mastra

Template: [`templates/mastra-recon`](https://github.com/esploro-group/closegate/tree/main/templates/mastra-recon)
(tested with `@mastra/core` 1.89, `@mastra/mcp` 2.13, Node 26).

```ts
const mcp = new MCPClient({ servers: { closegate: { command: "uv", args: [...], env: {...} } } });
const tools = await mcp.listTools();          // keys: closegate_<tool>
const agent = new Agent({
  id: "closegate-recon", name: "closegate-recon", instructions: "...",
  model: "anthropic/claude-opus-5-5", tools,
  hooks: {
    beforeToolCall: async ({ toolName, input }) =>
      GATED_TOOLS.has(toolName) && !(await askHuman(toolName, input))
        ? { proceed: false, output: "A human declined. Escalate instead." }
        : undefined,
  },
});
```

```bash
cd templates/mastra-recon && npm install
npm run demo     # needs ANTHROPIC_API_KEY
npm run smoke    # keyless: list + execute tools through MCPClient (no agent loop)
```

This template replaces an earlier version that used the removed
`MCPConfiguration` API and `uvx closegate-engine`.
