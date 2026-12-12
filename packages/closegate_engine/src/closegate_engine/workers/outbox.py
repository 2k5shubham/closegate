"""Outbox drain worker.

The transactional-outbox pattern: external side-effects (Slack messages,
webhooks, downstream sync) are persisted to the ``outbox`` table inside
the same SQLite transaction as the gate's state mutation. A separate
worker drains the table — calling user-supplied dispatchers — with
exponential backoff and dead-letter handling.

This module ships the drain mechanism + a small accessor (``OutboxRepo``)
for engine code that needs to read/inspect the queue. It does **not**
auto-start; production deployments run ``OutboxWorker`` as a separate
process / thread / cron-driven invocation.

Usage::

    from closegate_engine.workers.outbox import OutboxWorker

    def my_slack_dispatcher(event_type: str, payload: dict) -> None:
        if event_type == "slack.notify":
            send_slack(payload["text"])

    worker = OutboxWorker(
        db_path=Path("data/recon.db"),
        dispatcher=my_slack_dispatcher,
        max_attempts=5,
        backoff_base_seconds=2.0,
    )
    worker.drain()  # process all PENDING entries once
    # or: worker.run_forever(poll_interval_seconds=10)
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from closegate_policy.clock import gate_now_utc

from closegate_engine.store import db as dbmod

logger = logging.getLogger("closegate_engine.workers.outbox")

# When a row transitions to DEAD_LETTER the worker writes this audit-event
# type so SOC 2 Type-2 monitoring (and the soc2-monitor CLI) can detect
# undelivered side-effects without parsing logs. CC4.2 / CC7.2 evidence.
DEAD_LETTER_EVENT_TYPE = "OUTBOX_DEAD_LETTER"
DEAD_LETTER_ACTOR_ID = "engine:outbox-worker"


# ---------------------------------------------------------------------------
# Data shape
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OutboxRow:
    """One row from the outbox table."""

    id: str
    event_type: str
    payload: dict[str, Any]
    created_at_utc: str
    attempts: int
    status: str
    last_attempt_utc: str | None
    last_error: str | None


def _row_to_entry(row: sqlite3.Row) -> OutboxRow:
    return OutboxRow(
        id=row["id"],
        event_type=row["event_type"],
        payload=json.loads(row["payload"]),
        created_at_utc=row["created_at_utc"],
        attempts=row["attempts"],
        status=row["status"],
        last_attempt_utc=row["last_attempt_utc"],
        last_error=row["last_error"],
    )


# ---------------------------------------------------------------------------
# Repository (read + state-transition helpers)
# ---------------------------------------------------------------------------


class OutboxRepo:
    """Thin DAO over the outbox table.

    Reads + state-transition writes only — the production INSERTs come
    from :func:`closegate_policy.txn.atomic` inside the gate transaction.
    """

    @staticmethod
    def list_pending(cx: sqlite3.Connection, limit: int = 100) -> list[OutboxRow]:
        rows = cx.execute(
            "SELECT * FROM outbox WHERE status = 'PENDING' ORDER BY created_at_utc LIMIT ?",
            (limit,),
        ).fetchall()
        return [_row_to_entry(r) for r in rows]

    @staticmethod
    def list_dead_letter(cx: sqlite3.Connection, limit: int = 100) -> list[OutboxRow]:
        rows = cx.execute(
            "SELECT * FROM outbox WHERE status = 'DEAD_LETTER' "
            "ORDER BY dead_letter_at_utc DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [_row_to_entry(r) for r in rows]

    @staticmethod
    def mark_processed(cx: sqlite3.Connection, outbox_id: str) -> None:
        cx.execute(
            "UPDATE outbox SET status = 'PROCESSED', "
            "last_attempt_utc = ?, last_error = NULL WHERE id = ?",
            (gate_now_utc().isoformat(), outbox_id),
        )

    @staticmethod
    def mark_failed(
        cx: sqlite3.Connection,
        outbox_id: str,
        error: str,
        *,
        max_attempts: int,
    ) -> bool:
        """Increment attempts, record error. If attempts >= max_attempts,
        transition to DEAD_LETTER and return True."""
        row = cx.execute(
            "SELECT attempts FROM outbox WHERE id = ?",
            (outbox_id,),
        ).fetchone()
        if row is None:
            return False
        new_attempts = row[0] + 1
        if new_attempts >= max_attempts:
            cx.execute(
                "UPDATE outbox SET status = 'DEAD_LETTER', attempts = ?, "
                "last_attempt_utc = ?, last_error = ?, "
                "dead_letter_at_utc = ? WHERE id = ?",
                (
                    new_attempts,
                    gate_now_utc().isoformat(),
                    error,
                    gate_now_utc().isoformat(),
                    outbox_id,
                ),
            )
            return True
        cx.execute(
            "UPDATE outbox SET attempts = ?, last_attempt_utc = ?, last_error = ? WHERE id = ?",
            (new_attempts, gate_now_utc().isoformat(), error, outbox_id),
        )
        return False


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------


Dispatcher = Callable[[str, dict[str, Any]], None]


class DispatcherFailed(Exception):
    """Raised by user dispatchers to signal a recoverable failure (will retry)."""


class OutboxWorker:
    """Drains the outbox table, calling user-supplied dispatchers.

    The dispatcher is a single callable that receives ``(event_type,
    payload)`` and either returns normally (success) or raises
    :class:`DispatcherFailed` (retry) or any other exception
    (counts as failure).

    After ``max_attempts`` failures the row transitions to
    ``DEAD_LETTER`` and is no longer retried; production deployments
    surface dead-letter rows as exceptions in the ops UI.
    """

    def __init__(
        self,
        *,
        db_path: Path,
        dispatcher: Dispatcher,
        max_attempts: int = 5,
        backoff_base_seconds: float = 2.0,
        batch_size: int = 50,
    ):
        self.db_path = db_path
        self.dispatcher = dispatcher
        self.max_attempts = max_attempts
        self.backoff_base_seconds = backoff_base_seconds
        self.batch_size = batch_size

    def drain(self) -> dict[str, int]:
        """Process all currently-pending outbox entries once.

        Returns a counts dict ``{"processed": N, "failed": M, "dead_letter": K}``.
        Useful for cron-style invocations or test harnesses.
        """
        cx = dbmod.connect(self.db_path)
        counts = {"processed": 0, "failed": 0, "dead_letter": 0}
        try:
            pending = OutboxRepo.list_pending(cx, limit=self.batch_size)
            for entry in pending:
                # Check backoff: skip rows whose last_attempt is too recent
                # for their attempts count.
                if not self._is_eligible(entry):
                    continue
                try:
                    self.dispatcher(entry.event_type, entry.payload)
                except Exception as exc:  # noqa: BLE001
                    err = f"{type(exc).__name__}: {exc}"
                    logger.warning(
                        "outbox dispatch failed for %s (event_type=%s): %s",
                        entry.id,
                        entry.event_type,
                        err,
                    )
                    with dbmod.tx(cx):
                        is_dead = OutboxRepo.mark_failed(
                            cx, entry.id, err, max_attempts=self.max_attempts
                        )
                        if is_dead:
                            self._emit_dead_letter_audit(cx, entry, err)
                    if is_dead:
                        counts["dead_letter"] += 1
                    else:
                        counts["failed"] += 1
                else:
                    with dbmod.tx(cx):
                        OutboxRepo.mark_processed(cx, entry.id)
                    counts["processed"] += 1
            return counts
        finally:
            cx.close()

    def run_forever(self, *, poll_interval_seconds: float = 10.0) -> None:
        """Drain in a loop until interrupted.

        For production: run as a separate process / systemd unit / cron-
        invoked-script. The drain itself is single-threaded; if you need
        parallelism, run multiple workers (the table's row-level state
        transitions handle the contention via SQLite's BEGIN IMMEDIATE).
        """
        logger.info("OutboxWorker starting (db=%s)", self.db_path)
        try:
            while True:
                counts = self.drain()
                if counts["processed"] or counts["failed"] or counts["dead_letter"]:
                    logger.info("outbox drain: %s", counts)
                time.sleep(poll_interval_seconds)
        except KeyboardInterrupt:
            logger.info("OutboxWorker stopped (KeyboardInterrupt)")

    def _is_eligible(self, entry: OutboxRow) -> bool:
        """Exponential-backoff: row N attempts in must wait base*2^N seconds."""
        if entry.attempts == 0 or entry.last_attempt_utc is None:
            return True
        from datetime import datetime

        last = datetime.fromisoformat(entry.last_attempt_utc)
        wait_seconds = self.backoff_base_seconds * (2**entry.attempts)
        elapsed = (gate_now_utc() - last).total_seconds()
        return elapsed >= wait_seconds

    def _emit_dead_letter_audit(
        self,
        cx: sqlite3.Connection,
        entry: OutboxRow,
        error: str,
    ) -> None:
        """Write an OUTBOX_DEAD_LETTER audit row when a side-effect gives up.

        SOC 2 CC4.2 / CC7.2 evidence: undelivered side-effects must be
        surfaced through the same monitoring channel as gate decisions.
        The audit log is that channel.
        """
        from closegate_engine.domain.models import Actor, ActorKind, AuditEvent
        from closegate_engine.store.repos import ActorRepo, AuditRepo

        # Ensure the actor exists for the FK constraint. Idempotent.
        ActorRepo.upsert(
            cx,
            Actor(
                id=DEAD_LETTER_ACTOR_ID,
                kind=ActorKind.ENGINE,
                display_name="Outbox Worker",
            ),
        )
        AuditRepo.write(
            cx,
            AuditEvent(
                actor_id=DEAD_LETTER_ACTOR_ID,
                event_type=DEAD_LETTER_EVENT_TYPE,
                rationale=(
                    f"Outbox event_type={entry.event_type!r} dead-lettered after "
                    f"{self.max_attempts} attempts. Last error: {error}"
                ),
                payload_json={
                    "outbox_id": entry.id,
                    "event_type": entry.event_type,
                    "attempts": self.max_attempts,
                    "last_error": error,
                    "original_payload": entry.payload,
                },
            ),
        )
