"""Atomic transaction context for gate decisions.

> **M0.4 status.** Public surface ships today; the engine's existing
> reconciliation gate does not yet require atomic() (it uses the older
> `dbmod.tx()` directly). Workflow packages added in M3 will adopt this
> pattern, and M2 will retrofit the existing gate.

The atomic-transaction discipline closegate enforces is:

> **Every gate decision is paired with state mutation + audit-event
> append + outbox insert in one SQLite transaction. Either all happen
> or none.**

External side-effects (Slack, webhooks, downstream sync, ERP write-backs)
**never** fire inside the transaction — deadlock and double-fire risk.
Instead they are queued in the `outbox` table inside the transaction and
drained by a separate worker.

Usage::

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
    # On exception: SQLite rollback handles steps 2+3; outbox entries
    # are discarded (no partial fire).
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import ulid

from closegate_policy.clock import gate_now_utc


@dataclass(frozen=True)
class OutboxEntry:
    """An external-effect event queued for after-commit delivery."""

    event_type: str
    payload: dict[str, Any]


@dataclass
class Transaction:
    """A captured atomic-transaction context.

    The caller writes through ``cx`` as normal (state mutations, audit
    appends); pending outbox entries are queued via :meth:`add_outbox`
    and persisted at COMMIT time.
    """

    cx: sqlite3.Connection
    outbox_entries: list[OutboxEntry] = field(default_factory=list)

    def add_outbox(self, event_type: str, payload: dict[str, Any]) -> None:
        """Queue an external-effect event for after-commit delivery.

        The event is persisted to the `outbox` table inside the same
        transaction as the state mutation; if the transaction rolls back,
        the outbox entry is discarded.

        `event_type` is a free-form string (e.g. "slack.notify",
        "webhook.fire", "metric.match_confirmed"). The downstream worker
        dispatches based on this.

        `payload` must be JSON-serializable.
        """
        self.outbox_entries.append(
            OutboxEntry(event_type=event_type, payload=payload)
        )

    def _commit_outbox(self) -> None:
        """Internal: persist pending outbox entries before COMMIT."""
        if not self.outbox_entries:
            return
        now_iso = gate_now_utc().isoformat()
        rows = [
            (
                str(ulid.new()),
                entry.event_type,
                json.dumps(entry.payload, default=_json_default),
                now_iso,
            )
            for entry in self.outbox_entries
        ]
        self.cx.executemany(
            "INSERT INTO outbox(id, event_type, payload, created_at_utc, "
            "attempts, status) VALUES (?, ?, ?, ?, 0, 'PENDING')",
            rows,
        )


def _json_default(obj: Any) -> Any:
    """Decimal-aware JSON encoder default."""
    from decimal import Decimal

    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


@contextlib.contextmanager
def atomic(cx: sqlite3.Connection) -> Iterator[Transaction]:
    """Wrap gate-check + state-mutation + audit-append + outbox-insert in
    one SQLite transaction.

    Uses ``BEGIN IMMEDIATE`` so other writers are blocked for the duration
    (snapshot-isolated reads continue to work via WAL mode). On COMMIT,
    queued outbox entries are persisted in the same transaction. On
    exception, ROLLBACK discards everything including queued outbox
    entries — no partial side effects.
    """
    txn = Transaction(cx=cx)
    cx.execute("BEGIN IMMEDIATE")
    try:
        yield txn
    except Exception:
        cx.execute("ROLLBACK")
        raise
    # Commit path: persist outbox THEN commit. If the outbox INSERTs fail
    # (e.g. table missing), we still rollback — no half-committed state.
    try:
        txn._commit_outbox()
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise


# ---------------------------------------------------------------------------
# Idempotency-key helpers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IdempotencyHit:
    """A previously-recorded response for the same idempotency key."""

    key: str
    scope: str
    response_blob: str
    created_at_utc: str


def lookup_idempotency(
    cx: sqlite3.Connection,
    key: str,
) -> IdempotencyHit | None:
    """Return a prior response for `key` if recorded, else None.

    Tools that want replay-safe semantics check this BEFORE doing work.
    A hit means "we've already processed this — return the prior
    response verbatim".
    """
    row = cx.execute(
        "SELECT key, scope, response_blob, created_at_utc "
        "FROM idempotency_keys WHERE key = ?",
        (key,),
    ).fetchone()
    if row is None:
        return None
    return IdempotencyHit(
        key=row[0],
        scope=row[1],
        response_blob=row[2],
        created_at_utc=row[3],
    )


def record_idempotency(
    cx: sqlite3.Connection,
    key: str,
    scope: str,
    response_blob: str,
) -> None:
    """Persist a response for the given idempotency key.

    Should be called inside the `atomic()` transaction so the recording
    is rolled back if the gate decision fails. INSERT OR IGNORE — replays
    don't overwrite the original response.
    """
    cx.execute(
        "INSERT OR IGNORE INTO idempotency_keys(key, scope, response_blob, "
        "created_at_utc) VALUES (?, ?, ?, ?)",
        (key, scope, response_blob, gate_now_utc().isoformat()),
    )
