# ADR 0004 — Two databases split by the MCP boundary

**Status**: Accepted (Phase 0)

## Context

The brief calls the MCP server "the bridge". A bridge implies a real
boundary — the engine and agent are conceptually separate systems that
communicate via the protocol. Two options:

- **Single shared SQLite.** Engine and agent both connect to `data/state.db`.
  Sessions, chat messages, audit events, entries — all in one place.
- **Two databases by ownership.** `data/recon.db` owned by the engine
  (entries, matches, actors, audit). `data/agent.db` owned by the agent
  service (sessions, chat, telemetry, pending approvals).

## Decision

Two databases. They communicate only through MCP HTTP — the agent service
does not import engine code or hold a connection to `recon.db`.

## Consequences

### Positive

1. **The MCP boundary is real.** An auditor inspecting `recon.db` can be
   confident the agent didn't write to it. There is no shared connection
   to violate that property; the only path for the agent to affect engine
   state is by calling MCP tools, which go through the policy gate.
2. **Replaceability.** The engine could be rewritten as a real gRPC
   service tomorrow. The agent doesn't change.
3. **Schema clarity.** `recon.db` is the audit-relevant book of record.
   `agent.db` is orchestration: chat history, per-turn telemetry, UI
   approval state. Mixing them invites "is this column an audit event or
   a chat message?" confusion.
4. **Independent backup / retention.** `recon.db` has SOX-relevant
   retention requirements. `agent.db` is operational state that can be
   dropped between deployments.

### Negative

- **Two schema files to maintain.** Each side has its own
  `store/schema.sql`. We accept this; the schemas describe different
  things.
- **No cross-database join.** "What chat session triggered this audit
  event?" requires reading both DBs. We accept this; the audit row's
  `session_id` field (which the agent passes through MCP, opaque to the
  engine) lets a query reconstruct context.
- **One more thing to start.** Two processes for `make demo` instead of
  one. We accept this; it's what makes the demo honest about the
  architecture.

## What goes in each DB

| `recon.db` (engine) | `agent.db` (agent service) |
|---|---|
| `actors` — engine, human, and llm identities | `sessions` — chat session metadata |
| `entries` — GL/SL entries from the seed | `chat_messages` — append-only message stream |
| `matches` — proposed/confirmed/rejected pairings | `agent_traces` — per-turn telemetry |
| `audit_events` — append-only, tamper-evident | `pending_approvals` — UI approval envelopes |
| (the SOX-relevant book of record) | (orchestration metadata) |

## The session_id field on audit_events

`audit_events.session_id` is a TEXT column with no foreign-key constraint.
The engine doesn't model "session" as a concept — only the actor IDs that
get bound to the session on the agent side. When the agent calls MCP, it
passes the session ID along (in tool input where relevant; not as a header
because tools shouldn't accept identity-related fields). The engine
records it for audit traceability without claiming to validate it.

This is a deliberate seam: the engine is *aware* that an agent-side notion
of session exists, but doesn't enforce or own it. The agent owns the
session lifecycle in `agent.db.sessions`.
