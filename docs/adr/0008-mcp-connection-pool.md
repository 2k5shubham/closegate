# ADR 0008 — MCP connection pool + concurrency posture

**Status**: Accepted (post-Phase-7)

## Context

Each `mcp_client.read_resource()` / `call_tool()` originally opened a fresh
streamable-http session: POST init → GET handshake → POST request → DELETE
teardown — 5 round-trips per logical operation. The dashboard's
`refreshAll()` fires four parallel reads (status + matches + exceptions +
entries), so a single page refresh did 16-20 HTTP requests against the
engine MCP server. With a 15s polling interval (now removed for entries),
that compounded fast.

## Decision

Pool MCP `ClientSession`s by `(url, actor_id)` in the agent service:

- One long-lived session per `(engine_mcp_url, X-Actor-Id)` pair.
- Lazy creation on first request; cached for the process lifetime.
- `asyncio.Lock` per session serializes requests on it (the SDK's session
  could in principle multiplex, but a lock keeps the implementation
  predictable and the SSE stream behavior simple).
- Errors during a call invalidate the session entry; the next call
  recreates a fresh session and the original error bubbles up. One
  retry-on-fresh-session is built in, so transient MCP-server restarts
  don't surface to the user.
- `app.on_event("startup")` calls `init_pool()`; `shutdown` calls
  `close_pool()` so DELETEs are sent to clean up engine-side state.

`pool_stats()` is exposed on `/healthz` so the pool size and per-session
liveness are observable from the UI / scripts.

## Consequences

### Positive

- **Idle is silent.** Zero MCP HTTP requests when the dashboard isn't doing
  anything. (Previously: 4 sessions × 5 round-trips per 15-second poll.)
- **Page refresh is one session.** All four parallel reads share one
  session; 4 POSTs total instead of 4 × 5 = 20.
- **Forensic queries are cheap.** The Advanced tab's MCP inspector and
  audit-range filters reuse the existing pool entry for `human:demo-user`.

### Negative

- **Per-session lock serializes parallel reads on the same actor.** Previously
  parallel reads could complete concurrently (each on its own connection).
  Now they queue. Net latency is still much lower because connection setup
  cost dominates over request cost on local networks; the lock just stops
  the four reads from finishing in literal parallel.
- **Process-local pool.** Multi-worker uvicorn deployments would have one
  pool per worker — each maintains its own session. That's fine for the
  demo; for production we'd consider a shared async-pool service.

## Concurrency posture (full picture)

The pool is the agent-service half of a larger story. Layered top-down:

### 1. Multiple browser tabs / users

Each tab creates its own chat session with its own `llm:sess-xxx` actor.
Read-proxy traffic routes as `human:demo-user` for everyone in the demo
(single demo human). In production we'd allocate a per-user human actor.

### 2. Pool layer (agent service → engine MCP)

- Per-(url, actor) session, lock-serialized.
- `human:demo-user` reads from anywhere reuse one session.
- Each `llm:sess-xxx` chat session uses the Claude Agent SDK's own MCP
  connection (separate code path from `mcp_client.py`); doesn't go through
  the pool.
- Inspector calls with arbitrary actor IDs each get their own pool entry.

### 3. SQLite layer (engine)

- WAL mode: many readers + one writer. All read-proxy MCP resources are
  reads; they never block each other.
- `BEGIN IMMEDIATE` for state mutations: SQLite serializes writers. Two
  concurrent confirms on *different* matches both succeed (in serial).
  Two on the *same* match — one wins; the other reads
  `state != PROPOSED_MATCH` inside the policy gate and gets
  `Deny(STATE_INVALID)`. The audit log records both attempts:
  `MATCH_CONFIRMED` for the winner, `POLICY_VIOLATION (STATE_INVALID)`
  for the loser. Correctness is preserved; the second user sees an error.

### 4. Long-running operations

- Chat turns can hold their MCP session for several seconds while the
  agent thinks. Because the chat-turn session uses `llm:sess-xxx` and
  read-proxy traffic uses `human:demo-user`, they're different pool
  entries — no contention.
- The eval harness creates short-lived per-prompt sessions on a fresh
  isolated DB; doesn't touch the pool.

## Real concurrency risks (and how to handle them)

- **Stale UI in another tab.** Tab A confirms match X. Tab B still
  shows X as PROPOSED. User in tab B clicks Approve → backend returns
  `STATE_INVALID`. Today the UI shows a generic error. A future fix:
  refresh the affected match on a `STATE_INVALID` and surface "this
  match was already actioned by another user." Not a correctness bug,
  just a UX polish.
- **User clicks Approve quickly across many cards.** Each
  `/matches/{id}/confirm` POST goes through the same pooled session,
  serialized by the lock. They complete in submission order.
  Effectively a small queue; from the user's perspective it just works.
- **Engine MCP restarts mid-session.** The pool's retry-once logic
  recreates the session transparently. Errors during the retry bubble
  up; the user clicks again.

## Diagnostics

```sh
curl -s http://localhost:8000/healthz | jq
# {
#   "status": "ok",
#   "mcp_pool": {
#     "alive": true,
#     "sessions": [
#       { "url": "http://127.0.0.1:8001/mcp",
#         "actor_id": "human:demo-user",
#         "open": true }
#     ]
#   }
# }
```

The engine MCP server's logs show one `Created new transport with
session ID` on first contact, no `Terminating session` until shutdown
(or until the agent service stops). That's the pool working.

## Trade-off considered

Could have implemented a fully concurrent pool (no lock per session), but:

- The MCP SDK's `ClientSession` does support concurrent JSON-RPC requests
  via id correlation, but the SSE stream behavior under heavy concurrent
  use isn't something we wanted to gamble on for a take-home.
- Net latency win is dominated by connection setup, not in-flight
  parallelism — a few hundred μs of lock-queueing on local network is
  invisible.

If the dashboard ever needed truly parallel MCP traffic (e.g. a different
read fanning out to many resources at once), we'd revisit and either drop
the lock or keep multiple sessions per actor.
