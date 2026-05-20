# MCP server distribution

This directory contains the manifests that publish closegate's MCP
server to public registries so any compliant MCP client (Claude
Desktop, Cursor, OpenAI Apps SDK, Mastra, ...) can install it with one
line.

## Files

| File | Target registry | Purpose |
|---|---|---|
| `server.json` | [registry.modelcontextprotocol.io](https://registry.modelcontextprotocol.io) | The official MCP registry — canonical pip + Docker install paths, tool list with tier annotations, env-var schema |
| `smithery.yaml` | [smithery.ai](https://smithery.ai) | Smithery directory listing — config schema for one-click install via the Smithery CLI / web UI |

Both are manually curated; we do **not** auto-generate them from the
codebase because the registry surface is itself a contract — we want
to vet each tier annotation, env-var description, and category
manually.

## Install paths after registry submission

Once accepted, end-users install closegate via:

### Claude Desktop

```jsonc
// ~/Library/Application Support/Claude/claude_desktop_config.json (macOS)
// %APPDATA%\Claude\claude_desktop_config.json (Windows)
{
  "mcpServers": {
    "closegate": {
      "command": "uvx",
      "args": ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
      "env": {
        "CLOSEGATE_ACTOR_ID": "human:your-name",
        "CLOSEGATE_DB_PATH": "/Users/you/.closegate/recon.db"
      }
    }
  }
}
```

### Cursor

```jsonc
// .cursor/mcp.json
{
  "mcpServers": {
    "closegate": {
      "command": "uvx",
      "args": ["closegate-engine", "mcp", "serve"],
      "env": { "CLOSEGATE_ACTOR_ID": "human:your-name" }
    }
  }
}
```

### Smithery CLI (one-line install)

```sh
npx -y @smithery/cli install closegate-engine --client claude
```

### Docker

```sh
docker run --rm -i \
  -v $HOME/.closegate:/data \
  -e CLOSEGATE_ACTOR_ID="human:your-name" \
  -e CLOSEGATE_DB_PATH=/data/recon.db \
  ghcr.io/closegate/closegate-engine:0.1.0 \
  closegate-engine mcp serve --transport stdio
```

## Submission checklist

- [ ] PyPI publish succeeded for the version listed in `server.json`
- [ ] Docker image pushed to GHCR for the version listed
- [ ] Tools list in `server.json` matches `closegate_engine.mcp_server.tools` + AP MCP tools (currently 15)
- [ ] Tier annotations match `@register_tool(tier=...)` decorations in code
- [ ] `categories` and `keywords` are still relevant
- [ ] Submit `server.json` PR to <https://github.com/modelcontextprotocol/registry>
- [ ] Submit `smithery.yaml` via <https://smithery.ai/new>
- [ ] Update top-level `README.md` install snippet with the registry URL once live

## Why list it on multiple registries

- **registry.modelcontextprotocol.io** is the canonical MCP discovery
  surface — included in `npx mcp-registry-cli`, listed by default in
  Claude Desktop and Cursor's "browse servers" panes.
- **Smithery** has a richer config-schema UX and a lower-friction
  one-line installer (`npx @smithery/cli install ...`); popular with
  the Cursor + Mastra crowd.
- Both submissions use the same underlying PyPI / Docker artifacts so
  there's no maintenance fork.
