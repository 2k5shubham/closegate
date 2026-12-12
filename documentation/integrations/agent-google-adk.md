---
title: Use closegate with Google ADK
description: Connect a Google Agent Development Kit agent to closegate with McpToolset and pause gated tools with require_confirmation.
---

# Google ADK

Example: [`examples/google-adk`](https://github.com/esploro-group/closegate/tree/main/examples/google-adk)
(tested with `google-adk[mcp]` 2.16.1; the `[mcp]` extra is required).

```python
conn = StdioConnectionParams(server_params=StdioServerParameters(command="uv", args=[...], env={...}),
                             timeout=60)
agent = LlmAgent(name="closegate_recon", model="gemini-2.5-flash", instruction=..., tools=[
    McpToolset(connection_params=conn, tool_filter=READ_ONLY_TOOLS),
    McpToolset(connection_params=conn, tool_filter=GATED_TOOLS, require_confirmation=True),
])
```

A gated call pauses with an `adk_request_confirmation` function call. To
resume, send a user message with a `FunctionResponse(id=<that call id>,
name="adk_request_confirmation", response={"confirmed": True})`. The
example uses two toolsets because ADK's `require_confirmation` callable
only receives the call arguments, not the tool name.

```bash
uv run --project examples/google-adk python examples/google-adk/agent.py       # needs GOOGLE_API_KEY
uv run --project examples/google-adk python examples/google-adk/smoke_test.py  # keyless
```
