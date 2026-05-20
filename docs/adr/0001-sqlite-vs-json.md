# ADR 0001 — SQLite over JSON for state

**Status**: Accepted (Phase 0)

## Context

The brief describes the engine as "in-memory" but the practical exercise
needs persistent state across processes (engine + agent + eval) and across
runs (so reviewers can inspect what happened). Two reasonable options:

- **JSON files on disk.** `entries.json`, `matches.json`, `audit_events.json`
  rewritten on every state change.
- **SQLite database.** `data/recon.db` with WAL mode.

## Decision

SQLite. Two databases, in fact, split by ownership across the MCP boundary
(see [ADR 0004](0004-two-databases-mcp-boundary.md)).

## Consequences

### Positive

1. **Concurrency.** Three processes touch state simultaneously (FastAPI
   workers, the MCP server in a separate process, the eval harness).
   WAL mode gives multi-reader / single-writer without code.
2. **Atomic SoD.** The check-and-write that compares proposer ID to
   confirmer ID, transitions match state, and writes the audit row is one
   `BEGIN IMMEDIATE` … `COMMIT`. JSON would need a global lockfile dance.
3. **Append-only audit.** `BEFORE UPDATE/DELETE` triggers raise on tamper.
   JSON has no equivalent — anyone with a text editor can rewrite history
   silently.
4. **Forensic queries.** "Every override on account 1030 over $50k in this
   close cycle" is a one-line SQL. JSON would need a script.
5. **Universal review interface.** `sqlite3 data/recon.db ".schema"` is a
   universal language. JSON-as-database invites "where's the source of
   truth?" questions.

### Negative

- **No human-readable diff.** A JSON database is `git diff`-friendly; a
  SQLite file isn't. Mitigated because the seed *is* JSON and audit
  events can be exported via SQL queries.
- **One more pragma to remember.** `PRAGMA journal_mode=WAL` must be set
  on every connection; we do this in `store/db.py:connect()`.

## When JSON would have been correct

A single-process CLI demo with no concurrent access, no SoX-style audit
needs, and no concurrent eval runs. We have all three.

JSON stays as the seed-data format only.
