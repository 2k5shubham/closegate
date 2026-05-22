---
title: closegate concurrency model — locks, txn, outbox
description: How closegate keeps state consistent under concurrent actors, retries, and crashes. Reference for atomic transactions, advisory locks, and the transactional outbox.
---

# Concurrency model

<div class="answer-box" markdown>
**closegate keeps state consistent under concurrent actors, retries, and process crashes via three primitives**: the atomic transaction context (`closegate_policy.txn.atomic()`) wraps gate-check + state-mutation + audit-append + outbox-insert in one SQLite transaction; the advisory single-writer lock (`closegate_policy.locks.advisory()`) provides per-key mutual exclusion; and the transactional outbox worker (`closegate_engine.workers.outbox.OutboxWorker`) defers external side-effects until after commit, with backoff and dead-lettering.
</div>

This is the engineering reference for the primitives in `closegate_policy.locks`, `closegate_policy.txn`, and `closegate_engine.workers.outbox`.

For the plain-English version, see
[State machines (concept)](../concepts/state-machines.md).

## The three concurrency primitives

| Primitive | Module | Purpose |
|---|---|---|
| **Atomic transaction context** | `closegate_policy.txn.atomic()` | One SQLite transaction wrapping gate-check + state-mutation + audit-append + outbox-insert |
| **Advisory single-writer lock** | `closegate_policy.locks.advisory()` | Per-key mutual exclusion (workflow / period / entity) |
| **Transactional outbox + worker** | `closegate_engine.workers.outbox.OutboxWorker` | External side-effects deferred until after commit; retried with backoff; dead-lettered after N failures |

## The atomic-transaction discipline

closegate enforces this invariant: **every gate decision is paired
with state mutation + audit-event append + outbox insert in one SQLite
transaction**. Either all happen or none.

External side-effects (Slack messages, webhooks, downstream sync, ERP
write-backs) **never** fire inside the transaction. Two reasons:

1. **Deadlock risk.** If your Slack webhook is slow and your gate
   transaction holds `BEGIN IMMEDIATE`, you've extended the lock window
   for every other writer.
2. **Double-fire risk.** If the side-effect succeeds but the
   transaction COMMIT fails (disk full, foreign-key violation, etc.),
   you've sent a Slack message about a state change that didn't
   actually persist.

The outbox pattern solves both: the side-effect is queued in the same
transaction as the state mutation, then dispatched by a separate
worker that owns the retry semantics.

## Usage: `atomic()`

```python
import sqlite3
from closegate_policy.txn import atomic

cx = sqlite3.connect("data/recon.db")
with atomic(cx) as txn:
    # 1. Gate-check (your existing policy.gate(...) call)
    decision = policy.gate(action, match, actor, accounts, rationale)
    if isinstance(decision, Allow):
        # 2. State mutation
        MatchRepo.transition(cx, match.id, MatchState.CONFIRMED)
        # 3. Audit-event append
        AuditRepo.write(cx, AuditEvent(...))
        # 4. Queue outbox events for after-commit delivery
        txn.add_outbox("slack.notify", {"match_id": match.id, ...})
        txn.add_outbox("metric.match_confirmed", {"amount_usd": "..."})

# On context exit: all four steps are committed atomically.
# On exception: SQLite ROLLBACK handles steps 2+3; queued outbox
# entries are discarded (no partial fire).
```

## Usage: `advisory()`

When a workflow needs to ensure no parallel run on the same logical
key — most commonly `(workflow, period, entity)`:

```python
import sqlite3
from closegate_policy.locks import advisory, LockHeld

cx = sqlite3.connect("data/recon.db")
try:
    with advisory(cx, key="reconciliation:2026-04:us-parent",
                  holder_id="engine:v1"):
        run_my_workflow()
except LockHeld as exc:
    print(f"Skipping — already running: {exc}")
```

The lock is a row in the `advisory_locks` table; the context manager
acquires it via `INSERT OR IGNORE` + checks `rowcount`. Race-free
under WAL mode. Released on context exit (success or exception).

If the lock is already held, `LockHeld` is raised immediately — no
wait, no spin. Callers decide whether to retry, queue, or skip.

## Usage: idempotency keys

Tools that want replay-safe semantics persist their response keyed by
the idempotency_scope from `@register_tool(...)`:

```python
from closegate_policy.txn import atomic, lookup_idempotency, record_idempotency

key = f"propose_match:{gl_entry_id}:{','.join(sorted(sl_entry_ids))}"

# Check first — replays return the prior response verbatim
hit = lookup_idempotency(cx, key)
if hit is not None:
    return json.loads(hit.response_blob)

# Otherwise process + record
with atomic(cx) as txn:
    result = do_the_work()
    record_idempotency(
        cx, key=key,
        scope="(gl_entry_id, sl_entry_ids)",
        response_blob=json.dumps(result),
    )
return result
```

The `record_idempotency` call inside `atomic()` ensures the recording
is rolled back if the work fails — a failed call doesn't get cached as
"successfully done".

`record_idempotency` uses `INSERT OR IGNORE`; concurrent calls with
the same key race for the row, and the loser's response_blob is
discarded. This is the right semantics for "exactly once" in the
presence of retries.

## Usage: outbox worker

The worker is opt-in. Production deployments run it as a separate
process / systemd unit / cron-invoked script:

```python
from pathlib import Path
from closegate_engine.workers.outbox import OutboxWorker

def my_dispatcher(event_type: str, payload: dict) -> None:
    if event_type == "slack.notify":
        send_slack(payload["text"])
    elif event_type.startswith("metric."):
        statsd.incr(f"closegate.{event_type}")
    elif event_type == "webhook.fire":
        requests.post(payload["url"], json=payload["body"], timeout=10)
    else:
        # Unknown event types should be logged but not raise — we don't
        # want the worker to die on a typo
        logger.warning("unknown outbox event_type: %s", event_type)

worker = OutboxWorker(
    db_path=Path("data/recon.db"),
    dispatcher=my_dispatcher,
    max_attempts=5,            # dead-letter after 5 failures
    backoff_base_seconds=2.0,  # retry at 2s, 4s, 8s, 16s, 32s
)

# One-shot drain (e.g. cron):
counts = worker.drain()
# {"processed": N, "failed": M, "dead_letter": K}

# Long-running:
worker.run_forever(poll_interval_seconds=10)
```

Dispatcher behavior:

- **Returns normally** → the row transitions to `PROCESSED`
- **Raises `DispatcherFailed`** → the row attempts++; if attempts ≥
  max_attempts, it transitions to `DEAD_LETTER` and is no longer
  retried
- **Raises any other exception** → same as `DispatcherFailed`

The worker holds no in-memory queue; all state is in the SQLite
`outbox` table, so the worker can be killed and restarted without
losing events.

## Schema (recap)

The three M0.4 tables, all additive — no migration of pre-existing
tables required:

```sql
-- Idempotency: dedupe replayed tool calls
CREATE TABLE idempotency_keys (
  key             TEXT PRIMARY KEY,
  scope           TEXT NOT NULL,
  response_blob   TEXT,
  created_at_utc  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Advisory locks: single-writer per logical key
CREATE TABLE advisory_locks (
  key             TEXT PRIMARY KEY,
  acquired_at_utc TEXT NOT NULL,
  holder_id       TEXT
);

-- Outbox: external effects deferred until after gate transaction commits
CREATE TABLE outbox (
  id                  TEXT PRIMARY KEY,             -- ULID
  event_type          TEXT NOT NULL,
  payload             TEXT NOT NULL,                -- JSON string
  created_at_utc      TEXT NOT NULL DEFAULT (datetime('now')),
  attempts            INTEGER NOT NULL DEFAULT 0,
  status              TEXT NOT NULL DEFAULT 'PENDING'
                      CHECK(status IN ('PENDING','PROCESSED','FAILED','DEAD_LETTER')),
  last_attempt_utc    TEXT,
  last_error          TEXT,
  dead_letter_at_utc  TEXT
);
```

## What this isn't yet (M2 scope)

The closegate gate's existing reconciliation path **does not yet
require `atomic()`**. It uses the older `dbmod.tx()` directly, which
gives transactional state + audit but no outbox handoff. Adopters
building new workflows should use `atomic()`; the existing gate gets
retrofitted in M2.

Specifically deferred to M2:

- **Pure-function gate.** Today `closegate_policy.gate.Policy` re-
  exports the engine's `Policy`. M2 lifts the body to a pure function
  over duck-typed contexts so the gate is testable + composable
  without engine imports.
- **Recovery sweeper.** At startup, find orphaned `RUNNING` workflow
  runs / `AWAITING_APPROVAL` agent sessions and transition them to
  `FAILED` / `ABORTED` with audit notes. Module declared at
  `closegate_engine/workers/recovery.py`; implementation lands in M2.
- **Hash-chained audit.** SQLite triggers prevent in-process tamper;
  hash-chaining gives cross-process tamper-evidence. M5 roadmap.
- **Tier-routing the existing gate.** Today `@register_tool(tier=...)`
  records metadata in the closegate_policy registry but the existing
  gate doesn't consult it. The M2 lift wires this in.

## Where to go next

- [State machines (concept)](../concepts/state-machines.md) — the
  plain-English version of "what happens when two people click Approve"
- [Architecture at a glance](architecture-at-a-glance.md) — where
  these primitives sit in the topology
- [Extending closegate](extending-closegate.md) — how to subscribe to
  audit events + use the txn primitives in your own workflows
- [The policy gate](../concepts/the-policy-gate.md) — the chokepoint
  that runs inside `atomic()`
