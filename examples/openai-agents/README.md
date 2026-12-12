# OpenAI Agents SDK + closegate

[`openai-agents`](https://pypi.org/project/openai-agents/) (tested with 0.27.0) using
`agents.mcp.MCPServerStdio`:

- `tool_filter=create_static_tool_filter(allowed_tool_names=...)` exposes only
  the reconciliation tools.
- `require_approval={"always": {"tool_names": [T1/T2 tools]}, "never": {...}}`
  pauses the run with `result.interruptions`. The example asks a human, calls
  `state.approve(item)` or `state.reject(item, rejection_message=...)`, and
  resumes with `Runner.run(agent, state)`.

The agent runs as `llm:openai-agent`.

```bash
# needs OPENAI_API_KEY (model via OPENAI_MODEL, default gpt-4.1)
uv run --project examples/openai-agents python examples/openai-agents/agent.py

# keyless smoke test
uv run --project examples/openai-agents python examples/openai-agents/smoke_test.py
```

The smoke test runs the real `Runner.run` loop with a scripted `Model` in
place of the LLM. Along the way it checks MCP tool listing and filtering,
the approval interruption, resuming from `RunState`, and the closegate
refusal coming back as tool output.

The SDK pulls in `mcp` 2.x, and the closegate server currently runs `mcp`
1.x. The 2.x client first tries a `server/discover` request, which the 1.x
server rejects with a logged warning. The client then falls back to
`initialize`, and everything after that works.
