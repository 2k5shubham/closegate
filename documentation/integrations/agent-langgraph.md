---
title: Use closegate with LangGraph
description: Load closegate's MCP tools with langchain-mcp-adapters and pause gated calls with LangChain's HumanInTheLoopMiddleware on a LangGraph agent.
---

# LangGraph

Template: [`templates/langgraph-recon`](https://github.com/esploro-group/closegate/tree/main/templates/langgraph-recon)
(tested with `langchain-mcp-adapters` 0.3.2, `langchain` 1.6, `langgraph` 1.3.3).

```python
tools = await MultiServerMCPClient({"closegate": {
    "transport": "stdio", "command": "uv", "args": [...],
    "env": {"CLOSEGATE_ACTOR_ID": "llm:langgraph-demo", ...},
}}).get_tools()

agent = create_agent(model, tools=tools, middleware=[
    HumanInTheLoopMiddleware(interrupt_on={t: {"allowed_decisions": ["approve", "reject"]}
                                           for t in GATED_TOOLS}),
], checkpointer=InMemorySaver())

result = await agent.ainvoke({"messages": [("user", task)]}, config)
while "__interrupt__" in result:
    decisions = [decide(r) for r in result["__interrupt__"][0].value["action_requests"]]
    result = await agent.ainvoke(Command(resume={"decisions": decisions}), config)
```

```bash
uv run --project templates/langgraph-recon python templates/langgraph-recon/main.py       # needs a key
uv run --project templates/langgraph-recon python templates/langgraph-recon/smoke_test.py  # keyless
```

This template replaces an earlier version that launched the server with
`uvx closegate-engine`, which can't be installed from PyPI yet.
