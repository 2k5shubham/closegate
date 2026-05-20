# ADR 0005 — Claude Agent SDK over raw Anthropic SDK

**Status**: Accepted (Phase 3)

## Context

The natural-language interaction service drives an LLM through a tool-use
loop with MCP integration, prompt caching, and (for HITL) the ability to
pause and resume mid-conversation. Two options:

- **Raw `anthropic` Python SDK.** Build the loop ourselves: stream
  messages, parse tool-use blocks, dispatch to MCP, feed results back,
  manage prompt cache breakpoints, handle errors.
- **`claude-agent-sdk`.** Anthropic's higher-level harness that drives
  the `claude` CLI internally and handles the loop, MCP wiring, prompt
  caching, and pause/resume primitives.

## Decision

`claude-agent-sdk`. Configure with `McpHttpServerConfig` pointing at the
engine; restrict `allowed_tools` to the seven recon tools; configure the
system prompt from the rendered `recon_operator.md` skill; let the SDK
manage everything else.

## Consequences

### Positive

1. **Less glue code.** No tool-use parsing, no MCP wiring boilerplate, no
   manual cache breakpoint placement. The agent loop in
   `packages/agent_service/.../agent/loop.py` is ~150 lines including
   docstrings.
2. **MCP integration is built in.** `McpHttpServerConfig({"type": "http",
   "url": ..., "headers": {"X-Actor-Id": ...}})` — that's it. The SDK
   handles tool discovery, dispatch, and result threading.
3. **Pause/resume comes free.** When a tool returns
   `requires_human_approval`, we break the loop and persist a
   `pending_approvals` row. The SDK doesn't fight this pattern.
4. **Telemetry is structured.** `AssistantMessage.usage` carries
   cache-read / cache-creation / input / output token counts; we store
   these in `agent_traces` for the latency dimension.

### Negative

- **The `claude` CLI is an external dependency.** The SDK spawns it as a
  subprocess. We need it on `$PATH` (verified by `closegate-agent
  doctor`).
- **Less control over the loop.** If we needed to inject a custom step
  between tool results and the next assistant turn, we'd have to drop
  back to the raw SDK. We don't need that today.
- **Auth path is via env var.** The SDK reads `ANTHROPIC_API_KEY` from
  the environment of the spawned `claude` subprocess. Our agent service
  reads `.env` via pydantic-settings, then propagates the key into
  `os.environ` so the subprocess sees it. This was a Phase 7 lesson —
  see the adversarial dimension's key-resolution helper.

## When the raw SDK would have been correct

If we needed:
- A custom prompt-cache breakpoint strategy (e.g. inserting cache markers
  at specific message boundaries).
- Multi-LLM routing (Claude for some tools, GPT-4 for others).
- Streaming output to an SSE endpoint with custom transformations.

We don't need any of those.
