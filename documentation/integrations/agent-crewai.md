---
title: Use closegate with CrewAI
description: Give a CrewAI agent closegate's MCP tools with crewai-tools' MCPServerAdapter and gate T1/T2 tools with a before_tool_call hook.
---

# CrewAI

Example: [`examples/crewai`](https://github.com/esploro-group/closegate/tree/main/examples/crewai)
(tested with `crewai` and `crewai-tools[mcp]` 1.15.52 on Python 3.12;
CrewAI requires Python < 3.14).

```python
@before_tool_call(tools=GATED_TOOLS)
def require_human(context):
    return None if APPROVER(context) else False   # False blocks the call

with MCPServerAdapter(StdioServerParameters(command="uv", args=[...], env={...}),
                      *EXPOSED_TOOLS, connect_timeout=60) as tools:
    Crew(agents=[Agent(..., tools=tools)], tasks=[...]).kickoff()
```

```bash
uv run --project examples/crewai python examples/crewai/agent.py       # needs OPENAI_API_KEY or CREWAI_LLM
uv run --project examples/crewai python examples/crewai/smoke_test.py  # keyless
```

`crewai-tools` installs a large dependency tree (about 900 MB in a fresh
virtualenv).
