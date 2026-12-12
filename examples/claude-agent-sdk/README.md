# Claude Agent SDK + closegate

An agent built on [`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/) (tested with 0.2.193)
that reaches closegate only through MCP.

- `mcp_servers={"closegate": {"type": "stdio", ...}}` with `strict_mcp_config=True`,
  so user and project `.mcp.json` files are ignored.
- `tools=[]` turns off the built-in tools (Bash, Read, Edit, ...).
- The read-only (T0) closegate tools are listed in `allowed_tools` as
  `mcp__closegate__<tool>` and run without a prompt.
- Every other closegate tool falls through to `can_use_tool=route_to_human`,
  which asks at the terminal. It denies when no TTY is attached or
  `CLOSEGATE_AUTO_DENY=1` is set.

The agent runs as `llm:claude-agent`. A call the operator approves still goes
through closegate's gate under that identity.

```bash
# needs ANTHROPIC_API_KEY (or a logged-in Claude Code install)
uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/agent.py

# keyless smoke test
uv run --project examples/claude-agent-sdk python examples/claude-agent-sdk/smoke_test.py
```

The smoke test starts the SDK's bundled Claude Code CLI with the agent's
exact options and an empty config dir, and waits until `get_mcp_status()`
reports closegate `connected` with its tools listed. It then sends a
read-only call and a refused `confirm_match` to the same server config, and
checks the `can_use_tool` routing. There's no model call, so it doesn't
cover the model choosing tools.
