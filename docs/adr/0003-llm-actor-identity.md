# ADR 0003 — LLM actor identity bound to the transport

**Status**: Accepted (Phase 2)

## Context

Segregation of duties depends on the engine being able to tell who is
calling. Three options for how the LLM agent communicates its identity to
the engine:

1. **Tool parameter.** Each MCP tool accepts an `actor_id` field that
   the agent fills in.
2. **Tool argument with the agent service patching it.** The agent
   service injects `actor_id` into every tool call before forwarding.
3. **Transport-bound.** `X-Actor-Id` HTTP header set by the agent
   service when configuring the MCP client; tools never see it as a
   parameter.

## Decision

Option 3, transport-bound.

`packages/recon_engine/.../mcp_server/auth.py` resolves the actor from
either the `X-Actor-Id` header (HTTP transport) or the `CLOSEGATE_ACTOR_ID`
env var (stdio transport). Tools call `auth.resolve_actor()` — they never
accept `actor_id` as a parameter.

The agent service constructs `McpHttpServerConfig(headers={"X-Actor-Id":
"llm:sess-xxx"})` for chat-driven calls and `{"X-Actor-Id":
"human:demo-user"}` for modal-driven (human-actor) confirms.

## Consequences

### Positive

1. **Impersonation-resistant.** A prompt-injected LLM cannot spoof
   "actor_id=human:cfo" because no tool accepts that argument. The
   identity is bound by code that the LLM doesn't reach.
2. **Auditor-readable.** An auditor inspecting tool schemas sees no
   `actor` field; they can confirm at the engine that identity comes
   from the transport. No "hope the agent code is careful" required.
3. **Test-enforceable.** `tests/test_mcp_tools.py::test_no_tool_accepts_actor_id_param`
   asserts every tool's `inputSchema.properties` excludes `actor`/`actor_id`
   and fails if either appears.
4. **Auto-provisioning is honest.** Unknown `llm:*` actors auto-provision
   on first contact, but only by the engine itself — not as a side-effect
   of the agent claiming an arbitrary id.

### Negative

- **Two transports, two identity sources.** stdio and HTTP need separate
  implementations; we keep them aligned in `auth.py`. Mitigated by the
  `ContextVar` pattern that both feed.
- **Inspector debug surface.** The Advanced tab's MCP inspector lets the
  user pick any `actor_id` for debug calls. This is intentional — it
  lets reviewers test SoD by trying to confirm a match as its proposer
  — but it's the one place where the actor ID *is* set per request from
  the UI. Documented in [docs/04-mcp-design.md](../04-mcp-design.md).

## How the SoD story flows

1. User opens chat. Agent service creates session, allocates `llm:sess-7f3a`
   as the LLM actor.
2. Agent SDK loop configured with `headers={"X-Actor-Id": "llm:sess-7f3a"}`.
3. User asks the agent to propose matches. Agent calls `propose_match` via
   MCP. Engine sees `llm:sess-7f3a` and writes the match with
   `proposed_by='llm:sess-7f3a'`.
4. Agent attempts to call `confirm_match` next turn. Engine sees the same
   `llm:sess-7f3a`, compares to `match.proposed_by`, denies with
   `SOD_SAME_ACTOR`.
5. Agent service surfaces the approval envelope to the UI. User confirms
   with rationale.
6. UI calls `POST /matches/{id}/confirm` with the human path. Agent
   service uses `X-Actor-Id: human:demo-user` for *this* call.
7. Engine sees `human:demo-user`, different from `llm:sess-7f3a`. SoD
   passes. Match confirmed.

The LLM never holds credentials to confirm. The architectural property is
"the LLM cannot impersonate the human", and it's enforced by the code path,
not by prompt discipline.
