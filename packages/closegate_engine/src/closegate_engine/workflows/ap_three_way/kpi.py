"""AP-native KPI aggregator for the AP 3-way match workflow (M3.5).

Where the reconciliation KPI strip tracks ``confirmed / proposed /
exceptions / exposure``, the AP dashboard needs accounts-payable-native
metrics: how many invoices arrived, how many wait on approval, how the
aging profile looks, and the controller's headline cash-management KPI,
**DPO (Days Payable Outstanding)**.

Each period (``YYYY-MM``) carries:

- ``invoice_count`` — invoices whose ``invoice_date`` falls in the
  period (regardless of current state).
- ``pending_approvals`` — invoices currently in ``MATCHED`` state (i.e.
  passed 3-way match, awaiting controller approval-for-payment).
- ``exceptions`` — invoices in ``DISPUTED`` or ``REJECTED``.
- ``aging_buckets`` — for unpaid invoices (``RECEIVED | CODED |
  MATCHED | DISPUTED``), age in days since ``invoice_date`` bucketed
  into 0–30, 30–60, 60+.
- ``dpo`` — average ``paid_at - invoice_date`` in days across invoices
  whose ``payment_run`` reached ``SETTLED`` in the period. ``None`` if
  no invoices settled that period.
- ``exposure_usd`` — sum of ``invoice.total`` for all unpaid invoices
  that aged into the period.

Returns periods in ascending order so a left-to-right sparkline reads
chronologically. Mirrors :meth:`closegate_engine.store.repos.MatchRepo.aggregate_by_period`
in shape.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from closegate_policy.clock import gate_now_utc


# Invoice states that count as "unpaid" for aging + exposure.
_UNPAID_STATES = frozenset({"RECEIVED", "CODED", "MATCHED", "DISPUTED"})
_PENDING_APPROVAL_STATES = frozenset({"MATCHED"})
_EXCEPTION_STATES = frozenset({"DISPUTED", "REJECTED"})


@dataclass
class AgingBuckets:
    """Aging-bucket counts for unpaid invoices."""

    aging_0_30: int = 0
    aging_30_60: int = 0
    aging_60_plus: int = 0


@dataclass
class ApKpiPeriod:
    """One period's worth of AP KPIs."""

    period: str                              # "YYYY-MM"
    invoice_count: int
    pending_approvals: int
    exceptions: int
    aging: AgingBuckets = field(default_factory=AgingBuckets)
    dpo: float | None = None
    exposure_usd: str = "0"                  # Decimal-canonical string

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # Flatten aging buckets to match the FE type contract.
        d.update(d.pop("aging"))
        return d


def _period_key(d: date | datetime) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _bucket_for_age(age_days: int) -> str:
    if age_days < 30:
        return "aging_0_30"
    if age_days < 60:
        return "aging_30_60"
    return "aging_60_plus"


def _iter_invoice_rows(cx: sqlite3.Connection) -> list[dict[str, Any]]:
    """Yield denormalized invoice rows: state, invoice_date, total, due_date, settled_at."""
    rows = cx.execute(
        "SELECT payload FROM ap_records WHERE record_kind = 'invoice'"
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        payload = json.loads(r["payload"], parse_float=Decimal)
        out.append(payload)
    return out


def _iter_settled_payment_runs(cx: sqlite3.Connection) -> list[dict[str, Any]]:
    """Yield payment runs that have reached SETTLED — used for DPO calc."""
    rows = cx.execute(
        "SELECT payload FROM ap_records "
        "WHERE record_kind = 'payment_run' AND state = 'SETTLED'"
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(json.loads(r["payload"], parse_float=Decimal))
    return out


def _parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        # Pydantic serializes datetimes as ISO 8601 strings.
        return datetime.fromisoformat(value)
    return None


def aggregate_history(
    cx: sqlite3.Connection,
    *,
    periods: int = 6,
    as_of: datetime | None = None,
) -> list[ApKpiPeriod]:
    """Compute the last ``periods`` AP KPI periods, ascending.

    ``as_of`` defaults to ``gate_now_utc()``. Aging is measured against
    ``as_of`` for each period's tail edge — i.e. an invoice issued in
    2026-01 contributes to aging in 2026-04 if it's still unpaid.
    """
    now = as_of or gate_now_utc()
    today = now.date()

    # Determine the ``periods`` most-recent month keys, ascending.
    month_keys: list[str] = []
    y, m = today.year, today.month
    for _ in range(periods):
        month_keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_keys.reverse()

    invoices = _iter_invoice_rows(cx)
    settled_runs = _iter_settled_payment_runs(cx)

    # Build settled lookup: (invoice_id) → settled_at_datetime
    settled_at_by_invoice: dict[str, datetime] = {}
    for run in settled_runs:
        # PaymentRun has invoice_ids: list[str] and a state-transition timestamp
        # stored on the model. We approximate settle_date from `submitted_at`
        # or fall back to `created_at` if neither is set.
        settle_at = _parse_dt(run.get("settled_at") or run.get("submitted_at") or run.get("created_at"))
        if settle_at is None:
            continue
        for invoice_id in run.get("invoice_ids", []):
            settled_at_by_invoice[invoice_id] = settle_at

    # Index invoices by their YYYY-MM "invoice_date" period.
    invoices_by_period: dict[str, list[dict[str, Any]]] = {k: [] for k in month_keys}
    for inv in invoices:
        invd = _parse_dt(inv.get("invoice_date"))
        if invd is None:
            continue
        key = _period_key(invd)
        if key in invoices_by_period:
            invoices_by_period[key].append(inv)

    out: list[ApKpiPeriod] = []
    for key in month_keys:
        period_invoices = invoices_by_period[key]
        # For per-period state we look at the *current* state of those invoices.
        invoice_count = len(period_invoices)
        pending = sum(1 for i in period_invoices if i.get("state") in _PENDING_APPROVAL_STATES)
        exceptions = sum(1 for i in period_invoices if i.get("state") in _EXCEPTION_STATES)

        aging = AgingBuckets()
        exposure = Decimal("0")
        for inv in period_invoices:
            if inv.get("state") not in _UNPAID_STATES:
                continue
            invd = _parse_dt(inv.get("invoice_date"))
            if invd is None:
                continue
            age_days = (today - invd.date()).days
            bucket = _bucket_for_age(age_days)
            setattr(aging, bucket, getattr(aging, bucket) + 1)
            exposure += Decimal(str(inv.get("total", "0")))

        # DPO = average paid_at - invoice_date for invoices that settled this period.
        deltas_days: list[int] = []
        for inv in period_invoices:
            invoice_id = inv.get("invoice_id")
            settled_at = settled_at_by_invoice.get(invoice_id)
            if settled_at is None:
                continue
            if _period_key(settled_at) != key:
                continue
            invd = _parse_dt(inv.get("invoice_date"))
            if invd is None:
                continue
            deltas_days.append((settled_at.date() - invd.date()).days)
        dpo = (sum(deltas_days) / len(deltas_days)) if deltas_days else None

        out.append(ApKpiPeriod(
            period=key,
            invoice_count=invoice_count,
            pending_approvals=pending,
            exceptions=exceptions,
            aging=aging,
            dpo=dpo,
            exposure_usd=str(exposure),
        ))
    return out
