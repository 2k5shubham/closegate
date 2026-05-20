# Architecture

## Topology (4 processes, 2 databases)

```
┌────────────────────┐
│  Vue 3 + Tailwind  │   web/  ·  Vite dev :5173 (or built static)
│  Workspace |       │
│  Advanced          │
└──────────┬─────────┘
           │ /api/*  (Vite dev proxy or relative in prod)
           ▼
┌────────────────────────────────────────────────┐
│  FastAPI agent service          :8000          │
│  packages/agent_service/                       │
│                                                │
│  - /sessions, /chat                            │
│  - /matches/{id}/confirm | reject  (HUMAN)     │
│  - /entries, /matches/{state}, /policy ...     │  →  read-proxy
│  - /mcp/{tools,resources,call,read}            │
│  - /eval/{latest,runs}                         │
│                                                │
│  Claude Agent SDK ────►  spawns `claude` CLI   │
│                                                │
│  data/agent.db                                 │
│   sessions · chat_messages · agent_traces      │
│   pending_approvals                            │
└──────────┬─────────────────────────────────────┘
           │  MCP HTTP  (X-Actor-Id: human:demo-user | llm:sess-xxx)
           ▼
┌────────────────────────────────────────────────┐
│  Engine + MCP server            :8001          │
│  packages/recon_engine/                        │
│                                                │
│  Tools:    run_recon_pass · propose_match      │
│            confirm_match · reject_match        │
│            flag_exception · investigate_excep. │
│            generate_close_summary              │
│                                                │
│  Resources: recon://status · policy            │
│             entries · matches/{state} · audit  │
│             entry/{id} · match/{id}            │
│                                                │
│  Engine: matchers → pipeline → state machine   │
│          policy gate (the chokepoint)          │
│          service.py (only mutation API)        │
│                                                │
│  data/recon.db                                 │
│   actors · entries · matches · audit_events    │
│   (audit_events has BEFORE-UPDATE/DELETE       │
│    triggers — append-only, tamper-evident)     │
└────────────────────────────────────────────────┘
```

## Why this topology

### Why two processes (engine + agent)?

The MCP brief says "wrap the engine in a Model Context Protocol server".
We took that literally. The agent service has **no Python import path** into
the engine — every read or write goes through the MCP HTTP endpoint. ADR
[0004-two-databases-mcp-boundary.md](adr/0004-two-databases-mcp-boundary.md)
captures the reasoning: it's the difference between "MCP exists in the
implementation" and "MCP is the implementation contract".

Concretely this means:

- An auditor inspecting `data/recon.db` can be confident it wasn't touched by
  the agent — there is no shared connection.
- The engine could be replaced by a real gRPC service tomorrow without
  changing the agent.
- For local development: `closegate-engine` and `closegate-agent` are
  separate `[project.scripts]`; you start them in two terminals (or via the
  Makefile's `make demo`).

### Why two databases?

Each side owns its data. `recon.db` is the SOX-relevant book of record:
entries, matches, actors, audit events. `agent.db` is orchestration: chat
sessions, message history, per-turn telemetry, pending approval envelopes.
The engine doesn't know what a "session" is; the agent doesn't know what
"audit_events" looks like.

### Why does identity bind to the transport?

`X-Actor-Id` on every MCP call says who is asking. The LLM cannot pretend to
be the human, even by writing it into a tool argument — tools never accept
`actor_id` as a parameter. ADR
[0003-llm-actor-identity.md](adr/0003-llm-actor-identity.md) explains how
this makes SoD a property of the system, not of prompt discipline.

## Request lifecycle: "user proposes match via chat, then approves"

```
[Vue]   user types "propose matches for unreconciled entries"
        POST /api/chat {session_id, message}
            │
[Agent] FastAPI receives → chat_turn() spawns Claude Agent SDK loop
            │  · system_prompt = render_system_prompt(spec)
            │  · MCP server registered with X-Actor-Id: llm:sess-xxx
            │
[Claude] decides to call mcp__recon__run_recon_pass
            │
[Agent] SDK forwards via streamable-http to the engine
[Engine] auth.resolve_actor() → engine actor (LLM identity)
        service.run_recon_pass() → matchers + auto-confirm where allowed
        Above-threshold or strategy-blocked matches: APPROVAL_REQUIRED audit
        Returns summary.
[Claude] composes response: "I found 66 matches. 5 auto-confirmed; 61 above
         threshold or fuzzy/multi need your approval."
[Agent] Tool result inspected for `requires_human_approval` envelopes
        → pending_approvals row written → returned to UI in /chat response.
[Vue]   ChatPanel renders inline approval card with verbatim rule_text.
        User clicks "Review & approve".
        ApprovalModal opens. Required rationale field. Submit.
[Vue]   POST /api/matches/{id}/confirm {session_id, rationale}
[Agent] human-actor path: mcp_client.call_tool("confirm_match",
                          {match_id, rationale}, actor_id=human:demo-user)
[Engine] auth.resolve_actor() → human actor
        service.confirm_match() → policy.gate(): proposer (engine:v1)
        ≠ confirmer (human:demo-user) → SoD passes; rationale present →
        MISSING_RATIONALE check passes; transaction commits CONFIRMED state
        + MATCH_CONFIRMED audit row.
[Vue]   Modal closes; KPI strip refreshes to show one more confirmed match.
```

That round-trip is what makes SoD real — the LLM proposes; the human
confirms; the engine sees two distinct actor IDs and the gate accepts.

## Component responsibilities

| Layer | Responsibility | Doesn't do |
|---|---|---|
| **Vue (`web/`)** | Rendering KPIs, interaction surfaces, chat. | Holds no business rules — every check is server-side. |
| **Agent service (`packages/agent_service/`)** | Driving the Claude Agent SDK loop, persisting chat + telemetry, splitting LLM-actor turns from human-actor REST endpoints. | Never imports engine code; never touches `recon.db`. |
| **Engine (`packages/recon_engine/`)** | Matchers, policy gate, state machine, transactional state mutation, append-only audit. | No LLM calls; no awareness of chat sessions. |
| **MCP server (`packages/recon_engine/mcp_server/`)** | Tool/resource surface; transport-bound actor identity. | No business logic — wraps `service.*`. |
| **Eval harness (`eval/`)** | Runs the four dimensions, writes reports. | Doesn't run inside any production process. |

## Files most worth reading first

| Concern | Path |
|---|---|
| Single chokepoint for SoD/materiality/account 1030 | `packages/recon_engine/src/closegate_engine/engine/policy.py` |
| Verbatim-text discipline (PolicyReason → rule text) | `packages/recon_engine/src/closegate_engine/engine/policy_clauses.py` |
| Only public mutation API (transactional gate + audit) | `packages/recon_engine/src/closegate_engine/engine/service.py` |
| Tamper-evident schema | `packages/recon_engine/src/closegate_engine/store/schema.sql` |
| MCP tool surface (where transport identity meets engine) | `packages/recon_engine/src/closegate_engine/mcp_server/tools.py` |
| Claude Agent SDK driver + approval pause/resume | `packages/agent_service/src/closegate_agent/agent/loop.py` |
| Operator-role skill (verbatim spec text injected) | `packages/agent_service/src/closegate_agent/skills/recon_operator.md` |
| Most rubric-load-bearing test | `tests/test_policy_gate.py` |
