"""Multi-timezone close-overlap detection (M2.4).

A multi-entity close has an *overlap window* whenever two entities'
period-end cutoffs land at different UTC instants. Inside that window,
the same UTC transaction lands "in period" for one entity and "out of
period" for another — the most common cause of multi-jurisdictional
reconciliation discrepancies.

closegate surfaces overlap as a **first-class operator signal**, not a
hidden footnote. This module is the pure computation; the engine
exposes it via ``recon://entity-overlap`` and the UI banners it.

Per the project doc (§ 3.4): there is no SEC/GAAP rule mandating a
single global timezone. Cutoff is a substance-of-economics test;
showing the overlap explicitly lets the controller make an informed
choice (fold into the consolidating entity's period, or hold for next).

Reference: documentation/concepts/state-machines.md and
docs/04-money-and-time.md.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EntityCloseConfig:
    """The minimum closegate needs to compute one entity's close window."""

    entity_id: str
    name: str
    timezone: str  # IANA tz, e.g. "America/New_York"
    cutoff_time: str = "23:59"  # "HH:MM" in the entity's local time

    def cutoff(self) -> time:
        hh, mm = self.cutoff_time.split(":", 1)
        return time(int(hh), int(mm))


# ---------------------------------------------------------------------------
# Per-entity cutoff → UTC instant
# ---------------------------------------------------------------------------


def close_instant_utc(entity: EntityCloseConfig, period_end_date: date) -> datetime:
    """Return the UTC instant at which ``entity`` closes ``period_end_date``.

    ``period_end_date`` is the last calendar day of the entity's period
    (e.g. 2026-04-30 for an April monthly close). The returned UTC
    instant is the moment the entity stops accepting transactions for
    that period.
    """
    local_tz = ZoneInfo(entity.timezone)
    local_close = datetime.combine(
        period_end_date,
        entity.cutoff(),
        tzinfo=local_tz,
    )
    return local_close.astimezone(UTC)


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EntityClose:
    """One entity's resolved close instant for a given period."""

    entity_id: str
    name: str
    timezone: str
    cutoff_time: str
    close_at_utc: datetime


@dataclass(frozen=True)
class OverlapWindow:
    """A range during which two entities disagree on period membership.

    ``earliest_close`` is the UTC instant the first entity (in close-time
    order) shuts the period; ``latest_close`` is when the last one does.
    A transaction posted in this window:

    - is **out of period** for entities whose close already passed
    - is **in period** for entities whose close hasn't yet arrived

    ``duration_hours`` is the float gap, rounded to 2dp.
    """

    earliest_close: datetime
    latest_close: datetime
    duration_hours: float
    entities_already_closed: list[str]
    entities_still_open: list[str]
    straddles_utc_midnight: bool


@dataclass(frozen=True)
class OverlapAnalysis:
    """Full result of :func:`detect_overlap_windows`."""

    period_end_date: date
    entity_closes: list[EntityClose]
    has_overlap: bool
    overlap_windows: list[OverlapWindow]


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


def _round_hours(td: timedelta) -> float:
    return round(td.total_seconds() / 3600, 2)


def _straddles_utc_midnight(start: datetime, end: datetime) -> bool:
    """True if [start, end] crosses any UTC date boundary."""
    return start.astimezone(UTC).date() != end.astimezone(UTC).date()


def detect_overlap_windows(
    entities: Iterable[EntityCloseConfig],
    period_end_date: date,
) -> OverlapAnalysis:
    """Compute the close-overlap analysis for ``entities`` at ``period_end_date``.

    Returns an :class:`OverlapAnalysis` that the UI surfaces as a banner.
    Empty / single-entity inputs return ``has_overlap=False`` cleanly.

    The analysis enumerates **transition windows** (between consecutive
    close instants) rather than every pairwise gap, because that's how
    operators reason about it: "from when X closes to when Y closes,
    new posts land in period for Y but not X."
    """
    closes: list[EntityClose] = sorted(
        (
            EntityClose(
                entity_id=e.entity_id,
                name=e.name,
                timezone=e.timezone,
                cutoff_time=e.cutoff_time,
                close_at_utc=close_instant_utc(e, period_end_date),
            )
            for e in entities
        ),
        key=lambda c: c.close_at_utc,
    )

    if len(closes) < 2:
        return OverlapAnalysis(
            period_end_date=period_end_date,
            entity_closes=closes,
            has_overlap=False,
            overlap_windows=[],
        )

    windows: list[OverlapWindow] = []
    for i in range(len(closes) - 1):
        a = closes[i]
        b = closes[i + 1]
        if a.close_at_utc == b.close_at_utc:
            continue  # tied close instants — no overlap window between them
        already_closed = [c.entity_id for c in closes[: i + 1]]
        still_open = [c.entity_id for c in closes[i + 1 :]]
        windows.append(
            OverlapWindow(
                earliest_close=a.close_at_utc,
                latest_close=b.close_at_utc,
                duration_hours=_round_hours(b.close_at_utc - a.close_at_utc),
                entities_already_closed=already_closed,
                entities_still_open=still_open,
                straddles_utc_midnight=_straddles_utc_midnight(a.close_at_utc, b.close_at_utc),
            )
        )

    return OverlapAnalysis(
        period_end_date=period_end_date,
        entity_closes=closes,
        has_overlap=bool(windows),
        overlap_windows=windows,
    )


# ---------------------------------------------------------------------------
# JSON-friendly serialization (for MCP resources / REST)
# ---------------------------------------------------------------------------


def overlap_analysis_to_dict(analysis: OverlapAnalysis) -> dict:
    """JSON-safe dict for the wire."""
    return {
        "period_end_date": analysis.period_end_date.isoformat(),
        "has_overlap": analysis.has_overlap,
        "entity_closes": [
            {
                "entity_id": c.entity_id,
                "name": c.name,
                "timezone": c.timezone,
                "cutoff_time": c.cutoff_time,
                "close_at_utc": c.close_at_utc.isoformat(),
            }
            for c in analysis.entity_closes
        ],
        "overlap_windows": [
            {
                "earliest_close": w.earliest_close.isoformat(),
                "latest_close": w.latest_close.isoformat(),
                "duration_hours": w.duration_hours,
                "entities_already_closed": w.entities_already_closed,
                "entities_still_open": w.entities_still_open,
                "straddles_utc_midnight": w.straddles_utc_midnight,
            }
            for w in analysis.overlap_windows
        ],
    }


def parse_entities_from_dicts(rows: Iterable[dict]) -> list[EntityCloseConfig]:
    """Convert raw entity dicts (e.g. from entities.json) → typed configs."""
    out: list[EntityCloseConfig] = []
    for r in rows:
        out.append(
            EntityCloseConfig(
                entity_id=r["entity_id"],
                name=r["name"],
                timezone=r["timezone"],
                cutoff_time=r.get("cutoff_time", "23:59"),
            )
        )
    return out
