# Google ADK + closegate

[`google-adk[mcp]`](https://pypi.org/project/google-adk/) (tested with 2.16.1) using
`McpToolset` over `StdioConnectionParams`:

- One toolset has `tool_filter=` set to the read-only (T0) tools.
- A second toolset has `tool_filter=` set to the T1/T2 tools and
  `require_confirmation=True`. ADK pauses with an `adk_request_confirmation`
  function call. The example answers it with a `FunctionResponse` carrying
  `{"confirmed": true|false}`, and ADK resumes the paused call.

The split uses two toolsets because ADK's `require_confirmation` callable
gets only the call arguments, not the tool name. The `[mcp]` extra is
required: without it, `google.adk.tools.mcp_tool` exports nothing.

The agent runs as `llm:adk-agent`.

```bash
# needs GOOGLE_API_KEY (or Vertex AI credentials); model via ADK_MODEL
uv run --project examples/google-adk python examples/google-adk/agent.py

# keyless smoke test
uv run --project examples/google-adk python examples/google-adk/smoke_test.py
```

The smoke test runs `InMemoryRunner` with a scripted `BaseLlm`, approves the
paused `confirm_match`, and checks that closegate still refuses it.
