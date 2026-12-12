"""Recovery sweeper for orphaned workflow runs.

A workflow that holds an :mod:`closegate_policy.locks` advisory lock and
crashes (process kill, host reboot, unhandled exception escaping the lock
context) leaves its row behind in ``advisory_locks``. Any subsequent run
on the same ``(workflow, period, entity)`` key then raises
:class:`closegate_policy.locks.LockHeld` forever — the workflow is wedged.

The recovery sweeper is the documented exit hatch from the workflow_run
FSM docstring:

> *"Recovery sweeper transitions orphaned RUNNING runs to FAILED at
> startup."*

It scans ``advisory_locks`` for rows whose ``acquired_at_utc`` is older
than the configured staleness threshold (default 1 hour, matching the
workflow_run FSM's ``DEFAULT_TIMEOUT_SECONDS``), writes a
``WORKFLOW_RECOVERED`` audit row for each, then releases the lock.

Run at process startup before the engine accepts new workflow runs. The
sweep is idempotent — the release IS the recovery, so a re-run finds
nothing stale.

Usage::

    from pathlib import Path
    from closegate_engine.workers.recovery_sweeper import RecoverySweeper

    sweeper = RecoverySweeper(db_path=Path("data/recon.db"))
    counts = sweeper.run()
    # {"scanned": N, "recovered": M}
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from closegate_policy.clock import gate_now_utc
from closegate_policy.locks import release as release_lock
from closegate_policy.txn import atomic

from closegate_engine.domain.models import AuditEvent
from closegate_engine.store import db as dbmod

logger = logging.getLogger("closegate_engine.workers.recovery_sweeper")

RECOVERED_EVENT_TYPE = "WORKFLOW_RECOVERED"
SWEEPER_ACTOR_ID = "engine:recovery-sweeper"
DEFAULT_STALE_SECONDS = 60 * 60


@dataclass
class SweeperCounts:
    """Result of one sweep."""

    scanned: int = 0
    recovered: int = 0


class RecoverySweeper:
    """Release advisory locks whose holders are presumed dead.

    "Presumed dead" = ``acquired_at_utc`` older than
    ``stale_threshold_seconds``. Default matches the workflow_run FSM
    timeout: a workflow whose lock has lived past the timeout is by
    definition orphaned (either it crashed, or it ignored the timeout
    and should be considered FAILED anyway).
    """

    def __init__(
        self,
        *,
        db_path: Path,
        stale_threshold_seconds: int = DEFAULT_STALE_SECONDS,
        outbox_event_type: str | None = None,
    ):
        self.db_path = db_path
        self.stale_threshold_seconds = stale_threshold_seconds
        self.outbox_event_type = outbox_event_type

    def run(self) -> SweeperCounts:
        cx = dbmod.connect(self.db_path)
        counts = SweeperCounts()
        try:
            self._ensure_sweeper_actor(cx)

            now = gate_now_utc()
            cutoff = now - timedelta(seconds=self.stale_threshold_seconds)
            stale = self._fetch_stale_locks(cx, cutoff)

            for key, holder_id, acquired_at_utc in stale:
                counts.scanned += 1
                self._recover(
                    cx,
                    key=key,
                    holder_id=holder_id,
                    acquired_at_utc=acquired_at_utc,
                    now=now,
                )
                counts.recovered += 1
            return counts
        finally:
            cx.close()

    def _ensure_sweeper_actor(self, cx) -> None:
        from closegate_engine.domain.models import Actor, ActorKind
        from closegate_engine.store.repos import ActorRepo

        ActorRepo.upsert(
            cx,
            Actor(
                id=SWEEPER_ACTOR_ID,
                kind=ActorKind.ENGINE,
                display_name="Recovery Sweeper",
            ),
        )

    def _fetch_stale_locks(self, cx, cutoff: datetime) -> list[tuple[str, str | None, str]]:
        rows = cx.execute(
            "SELECT key, holder_id, acquired_at_utc FROM advisory_locks "
            "WHERE acquired_at_utc < ? "
            "ORDER BY acquired_at_utc",
            (cutoff.isoformat(),),
        ).fetchall()
        return [(r["key"], r["holder_id"], r["acquired_at_utc"]) for r in rows]

    def _recover(
        self,
        cx,
        *,
        key: str,
        holder_id: str | None,
        acquired_at_utc: str,
        now: datetime,
    ) -> None:
        from closegate_engine.store.repos import AuditRepo

        age_seconds = (now - datetime.fromisoformat(acquired_at_utc)).total_seconds()
        with atomic(cx) as txn:
            AuditRepo.write(
                cx,
                AuditEvent(
                    actor_id=SWEEPER_ACTOR_ID,
                    event_type=RECOVERED_EVENT_TYPE,
                    rationale=(
                        f"Released stale advisory lock {key!r}; held for "
                        f"{int(age_seconds)}s by {holder_id or '<unknown>'}."
                    ),
                    payload_json={
                        "lock_key": key,
                        "holder_id": holder_id,
                        "acquired_at_utc": acquired_at_utc,
                        "recovered_at_utc": now.isoformat(),
                        "age_seconds": int(age_seconds),
                        "stale_threshold_seconds": self.stale_threshold_seconds,
                    },
                ),
            )
            release_lock(cx, key)
            if self.outbox_event_type:
                txn.add_outbox(
                    self.outbox_event_type,
                    {
                        "lock_key": key,
                        "holder_id": holder_id,
                        "age_seconds": int(age_seconds),
                    },
                )
        logger.info(
            "recovered stale lock key=%s age_seconds=%d",
            key,
            int(age_seconds),
        )
