---
title: Use closegate with the OpenAI Agents SDK
description: Connect an OpenAI Agents SDK agent to closegate with MCPServerStdio, filter tools, and pause gated calls with require_approval.
---

# OpenAI Agents SDK

Example: [`examples/openai-agents`](https://github.com/esploro-group/closegate/tree/main/examples/openai-agents)
(tested with `openai-agents` 0.27.0).

```python
server = MCPServerStdio(
    name="closegate",
    params={"command": "uv", "args": [...], "env": {"CLOSEGATE_ACTOR_ID": "llm:openai-agent", ...}},
    cache_tools_list=True,
    client_session_timeout_seconds=60,
    tool_filter=create_static_tool_filter(allowed_tool_names=EXPOSED_TOOLS),
    require_approval={"always": {"tool_names": GATED_TOOLS},
                      "never": {"tool_names": READ_ONLY_TOOLS}},
)
async with server:
    result = await Runner.run(Agent(..., mcp_servers=[server]), task)
    while result.interruptions:
        state = result.to_state()
        for item in result.interruptions:
            state.approve(item) if ask_human(item) else state.reject(item, rejection_message="...")
        result = await Runner.run(agent, state)
```

```bash
uv run --project examples/openai-agents python examples/openai-agents/agent.py       # needs OPENAI_API_KEY
uv run --project examples/openai-agents python examples/openai-agents/smoke_test.py  # keyless
```

The smoke test runs `Runner.run` with a scripted `Model`. It approves the
paused `confirm_match` and checks that closegate's
`requires_human_approval` envelope comes back as the tool output.

Expect a warning in the server log. The SDK uses `mcp` 2.x, whose first
`server/discover` request the 1.x server rejects; the client then falls
back to `initialize`.
