---
title: Use closegate with the Claude Agent SDK
description: Give a Claude Agent SDK agent the closegate MCP server, pre-approve read-only tools, and route gated tools to a human with can_use_tool.
---

# Claude Agent SDK

Example: [`examples/claude-agent-sdk`](https://github.com/esploro-group/closegate/tree/main/examples/claude-agent-sdk)
(tested with `claude-agent-sdk` 0.2.193).

```python
options = ClaudeAgentOptions(
    mcp_servers={"closegate": {
        "type": "stdio", "command": "uv",
        "args": ["run", "--quiet", "--directory", REPO, "closegate-engine",
                 "mcp", "serve", "--transport", "stdio"],
        "env": {"CLOSEGATE_ACTOR_ID": "llm:claude-agent", "CLOSEGATE_DB_PATH": db, ...},
    }},
    strict_mcp_config=True,          # ignore user/project MCP configs
    tools=[],                        # no built-in Bash/Read/Edit
    allowed_tools=["mcp__closegate__generate_close_summary", ...],  # T0 only
    can_use_tool=route_to_human,     # T1/T2: ask a person
)
```

`can_use_tool` only fires for calls that `allowed_tools` didn't already
allow. That's why only T0 tools go in `allowed_tools`. The SDK emits a
`CanUseToolShadowedWarning` about this, and the example suppresses it
on purpose. To see every call, including allowed ones, add a
`PreToolUse` hook.

```bash
uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/agent.py       # needs a key
uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/smoke_test.py  # keyless
```

The smoke test starts the bundled Claude Code CLI with the agent's options
and waits for `get_mcp_status()` to report closegate `connected` with its
tools. It then checks a read-only call, a refused `confirm_match`, and the
callback routing. It makes no model call.
