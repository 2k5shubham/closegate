"""Aged-exception sweeper.

Implements the policy clause from `policy.yaml`:

> *"All exceptions older than 5 business days must be flagged for escalation
> to the finance controller."*

The sweeper:

1. Finds entries in EXCEPTION state whose age (in business days, per the
   entity's calendar) exceeds the configured threshold.
2. Writes an `EXCEPTION_ESCALATED` audit row for each so the controller's
   queue surfaces them.
3. Optionally fires an outbox notification (Slack / email / ticket) via
   the standard outbox pattern.

Run periodically — a nightly cron job is sufficient for most teams; close-
week deployments may want hourly. The sweeper is **idempotent**: re-running
it on the same period produces no new audit rows for already-escalated
exceptions (it tracks the per-entry `escalated_at_utc` via the existing
audit log).

Usage::

    from pathlib import Path
    from closegate_engine.workers.aged_exception import AgedExceptionSweeper

    sweeper = AgedExceptionSweeper(
        db_path=Path("data/recon.db"),
        threshold_business_days=5,
        calendar="US_FEDERAL",
        outbox_event_type="exception.escalated",  # optional
    )
    counts = sweeper.run()
    # {"scanned": N, "escalated": M, "skipped_already_escalated": K}
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from closegate_policy.calendar import Calendar, business_days_between
from closegate_policy.clock import gate_now_utc
from closegate_policy.txn import atomic

from closegate_engine.domain.models import AuditEvent, EntrySide, EntryState
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import AuditRepo, EntryRepo

logger = logging.getLogger("closegate_engine.workers.aged_exception")

ESCALATED_EVENT_TYPE = "EXCEPTION_ESCALATED"
SWEEPER_ACTOR_ID = "engine:sweeper"


@dataclass
class SweeperCounts:
    """Result of one sweeper run."""

    scanned: int = 0
    escalated: int = 0
    skipped_already_escalated: int = 0


class AgedExceptionSweeper:
    """Escalates EXCEPTION-state entries older than `threshold_business_days`."""

    def __init__(
        self,
        *,
        db_path: Path,
        threshold_business_days: int = 5,
        calendar: Calendar | str = Calendar.US_FEDERAL,
        outbox_event_type: str | None = None,
    ):
        self.db_path = db_path
        self.threshold_business_days = threshold_business_days
        self.calendar = calendar
        self.outbox_event_type = outbox_event_type

    # --- Public API ----------------------------------------------------------

    def run(self) -> SweeperCounts:
        """Scan + escalate aged exceptions. Idempotent.

        Returns counts of scanned, newly-escalated, and skipped (already-
        escalated) entries. Use the return value for ops dashboards or
        cron-style observability.
        """
        cx = dbmod.connect(self.db_path)
        counts = SweeperCounts()
        try:
            # Ensure the sweeper actor exists for the audit foreign-key.
            self._ensure_sweeper_actor(cx)

            now = gate_now_utc()
            today = now.date()
            already_escalated_ids = self._fetch_already_escalated_ids(cx)

            exception_entries = EntryRepo.list_by_state(cx, EntryState.EXCEPTION)
            for entry in exception_entries:
                # Sweeper only acts on GL-side exceptions — SL exceptions
                # mirror their GL counterparty's escalation.
                if entry.side != EntrySide.GL:
                    continue
                counts.scanned += 1
                if entry.entry_id in already_escalated_ids:
                    counts.skipped_already_escalated += 1
                    continue
                age = business_days_between(
                    entry.ts.date(),
                    today,
                    self.calendar,
                )
                if age >= self.threshold_business_days:
                    self._escalate(cx, entry, age=age, now=now)
                    counts.escalated += 1
            return counts
        finally:
            cx.close()

    # --- Internals -----------------------------------------------------------

    def _ensure_sweeper_actor(self, cx) -> None:
        """The sweeper writes audit rows; the actor must exist as a FK target."""
        from closegate_engine.domain.models import Actor, ActorKind
        from closegate_engine.store.repos import ActorRepo

        ActorRepo.upsert(
            cx,
            Actor(
                id=SWEEPER_ACTOR_ID,
                kind=ActorKind.ENGINE,
                display_name="Aged-Exception Sweeper",
            ),
        )

    def _fetch_already_escalated_ids(self, cx) -> set[str]:
        """Return entry_ids that already have an EXCEPTION_ESCALATED audit row."""
        rows = cx.execute(
            "SELECT DISTINCT entry_id FROM audit_events "
            "WHERE event_type = ? AND entry_id IS NOT NULL",
            (ESCALATED_EVENT_TYPE,),
        ).fetchall()
        return {r["entry_id"] for r in rows}

    def _escalate(self, cx, entry, *, age: int, now: datetime) -> None:
        """Write the EXCEPTION_ESCALATED audit row + queue outbox notification."""
        with atomic(cx) as txn:
            AuditRepo.write(
                cx,
                AuditEvent(
                    actor_id=SWEEPER_ACTOR_ID,
                    event_type=ESCALATED_EVENT_TYPE,
                    entry_id=entry.entry_id,
                    rationale=(
                        f"Aged exception escalated: {age} business days exceeds "
                        f"threshold {self.threshold_business_days}."
                    ),
                    payload_json={
                        "entry_id": entry.entry_id,
                        "account_code": entry.account_code,
                        "amount": str(entry.amount),
                        "currency": entry.currency,
                        "age_business_days": age,
                        "threshold_business_days": self.threshold_business_days,
                        "calendar": (
                            self.calendar.value
                            if isinstance(self.calendar, Calendar)
                            else str(self.calendar)
                        ),
                        "escalated_at_utc": now.isoformat(),
                    },
                ),
            )
            if self.outbox_event_type:
                txn.add_outbox(
                    self.outbox_event_type,
                    {
                        "entry_id": entry.entry_id,
                        "account_code": entry.account_code,
                        "amount_usd": str(entry.amount),
                        "currency": entry.currency,
                        "age_business_days": age,
                        "url_template": (
                            f"https://your-deployment.example/exceptions/{entry.entry_id}"
                        ),
                    },
                )
        logger.info(
            "escalated aged exception entry_id=%s age=%d days",
            entry.entry_id,
            age,
        )
