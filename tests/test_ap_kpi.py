"""closegate_engine.workflows.ap_three_way.kpi — KPI aggregator tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from closegate_engine.store import db as dbmod
from closegate_engine.workflows.ap_three_way.kpi import (
    AgingBuckets,
    ApKpiPeriod,
    aggregate_history,
)
from closegate_engine.workflows.ap_three_way.models import (
    Invoice,
    InvoiceLine,
    InvoiceState,
    PaymentRun,
    PaymentRunState,
)
from closegate_engine.workflows.ap_three_way.repos import (
    InvoiceRepo,
    PaymentRunRepo,
)
from closegate_policy.clock import fake_now


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)
    finally:
        cx.close()
    return db


def _seed_invoice(
    db_path: Path,
    *,
    invoice_id: str,
    invoice_date: datetime,
    state: InvoiceState = InvoiceState.RECEIVED,
    total: Decimal = Decimal("1000.00"),
    vendor_id: str = "VEN-1",
) -> None:
    inv = Invoice(
        invoice_id=invoice_id,
        vendor_id=vendor_id,
        vendor_name="Test Vendor",
        invoice_number=f"INV-{invoice_id}",
        invoice_date=invoice_date,
        received_at=invoice_date,
        state=state,
        lines=[
            InvoiceLine(
                line_no=1,
                sku="WIDGET",
                description="Widget",
                quantity=Decimal("1"),
                unit_price=total,
                currency="USD",
                total=total,
            ),
        ],
        currency="USD",
        total=total,
    )
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            InvoiceRepo.upsert(cx, inv)
    finally:
        cx.close()


def _seed_settled_run(
    db_path: Path,
    *,
    payment_run_id: str,
    invoice_ids: list[str],
    settled_at: datetime,
) -> None:
    run = PaymentRun(
        payment_run_id=payment_run_id,
        invoice_ids=invoice_ids,
        state=PaymentRunState.SETTLED,
        requested_by="human:ap-clerk",
        approved_by="human:controller",
        submitted_by="human:treasurer",
        total_amount=Decimal("1000.00"),
        currency="USD",
        submitted_at=settled_at - timedelta(hours=1),
        settled_at=settled_at,
    )
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            PaymentRunRepo.upsert(cx, run)
    finally:
        cx.close()


# --- Basic shape ------------------------------------------------------------


def test_aggregate_history_returns_n_ascending_periods(db_path):
    history = aggregate_history(dbmod.connect(db_path), periods=6)
    assert len(history) == 6
    # Ascending: each period <= next.
    for a, b in zip(history, history[1:], strict=False):
        assert a.period < b.period
    # All ApKpiPeriod instances.
    assert all(isinstance(p, ApKpiPeriod) for p in history)


def test_aggregate_handles_empty_db(db_path):
    history = aggregate_history(dbmod.connect(db_path), periods=6)
    for p in history:
        assert p.invoice_count == 0
        assert p.pending_approvals == 0
        assert p.exceptions == 0
        assert p.exposure_usd == "0"
        assert p.dpo is None


# --- Counts ---------------------------------------------------------------


def test_invoice_count_groups_by_invoice_date_period(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(db_path, invoice_id="I1", invoice_date=datetime(2026, 5, 1, tzinfo=UTC))
    _seed_invoice(db_path, invoice_id="I2", invoice_date=datetime(2026, 5, 15, tzinfo=UTC))
    _seed_invoice(db_path, invoice_id="I3", invoice_date=datetime(2026, 4, 10, tzinfo=UTC))

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].invoice_count == 2
    assert by_period["2026-04"].invoice_count == 1


def test_pending_approvals_counts_matched_state(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="MATCHED-1",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
        state=InvoiceState.MATCHED,
    )
    _seed_invoice(
        db_path,
        invoice_id="RECEIVED-1",
        invoice_date=datetime(2026, 5, 2, tzinfo=UTC),
        state=InvoiceState.RECEIVED,
    )
    _seed_invoice(
        db_path,
        invoice_id="PAID-1",
        invoice_date=datetime(2026, 5, 3, tzinfo=UTC),
        state=InvoiceState.PAID,
    )

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].pending_approvals == 1


def test_exceptions_counts_disputed_and_rejected(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="D1",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
        state=InvoiceState.DISPUTED,
    )
    _seed_invoice(
        db_path,
        invoice_id="R1",
        invoice_date=datetime(2026, 5, 2, tzinfo=UTC),
        state=InvoiceState.REJECTED,
    )
    _seed_invoice(
        db_path,
        invoice_id="OK1",
        invoice_date=datetime(2026, 5, 3, tzinfo=UTC),
        state=InvoiceState.MATCHED,
    )

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].exceptions == 2


# --- Aging buckets ---------------------------------------------------------


def test_aging_buckets_split_by_age(db_path):
    """Today = 2026-05-20. Issue dates picked to land in each bucket."""
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    # 0-30 days: invoice_date 2026-05-10 (10 days old)
    _seed_invoice(db_path, invoice_id="A0", invoice_date=datetime(2026, 5, 10, tzinfo=UTC))
    # 30-60 days: invoice_date 2026-04-10 (40 days old)
    _seed_invoice(db_path, invoice_id="A30", invoice_date=datetime(2026, 4, 10, tzinfo=UTC))
    # 60+ days: invoice_date 2026-02-10 (~100 days old)
    _seed_invoice(db_path, invoice_id="A60", invoice_date=datetime(2026, 2, 10, tzinfo=UTC))

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].aging.aging_0_30 == 1
    assert by_period["2026-04"].aging.aging_30_60 == 1
    assert by_period["2026-02"].aging.aging_60_plus == 1


def test_aging_excludes_paid_invoices(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="PAID-OLD",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
        state=InvoiceState.PAID,
    )
    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].aging.aging_0_30 == 0


# --- Exposure --------------------------------------------------------------


def test_exposure_sums_unpaid_totals(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="U1",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
        state=InvoiceState.RECEIVED,
        total=Decimal("250.00"),
    )
    _seed_invoice(
        db_path,
        invoice_id="U2",
        invoice_date=datetime(2026, 5, 2, tzinfo=UTC),
        state=InvoiceState.MATCHED,
        total=Decimal("750.00"),
    )
    # Paid invoices don't contribute.
    _seed_invoice(
        db_path,
        invoice_id="P1",
        invoice_date=datetime(2026, 5, 3, tzinfo=UTC),
        state=InvoiceState.PAID,
        total=Decimal("9999.00"),
    )

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert Decimal(by_period["2026-05"].exposure_usd) == Decimal("1000.00")


# --- DPO -------------------------------------------------------------------


def test_dpo_averages_paid_at_minus_invoice_date(db_path):
    """Two invoices issued May 1 + May 5, settled May 20 → DPO ~17.5 days."""
    fake = datetime(2026, 5, 25, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="DPO-1",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
        state=InvoiceState.PAID,
    )
    _seed_invoice(
        db_path,
        invoice_id="DPO-2",
        invoice_date=datetime(2026, 5, 5, tzinfo=UTC),
        state=InvoiceState.PAID,
    )
    _seed_settled_run(
        db_path,
        payment_run_id="PR-1",
        invoice_ids=["DPO-1", "DPO-2"],
        settled_at=datetime(2026, 5, 20, tzinfo=UTC),
    )

    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    # invoice 1: 19 days, invoice 2: 15 days → avg 17.0
    assert by_period["2026-05"].dpo == pytest.approx(17.0)


def test_dpo_is_none_when_no_settles_in_period(db_path):
    fake = datetime(2026, 5, 20, tzinfo=UTC)
    _seed_invoice(
        db_path,
        invoice_id="X1",
        invoice_date=datetime(2026, 5, 1, tzinfo=UTC),
    )
    with fake_now(fake):
        history = aggregate_history(dbmod.connect(db_path), periods=6)
    by_period = {p.period: p for p in history}
    assert by_period["2026-05"].dpo is None


# --- to_dict shape ---------------------------------------------------------


def test_to_dict_flattens_aging_buckets():
    """The web client expects flat keys: aging_0_30, aging_30_60, aging_60_plus."""
    p = ApKpiPeriod(
        period="2026-05",
        invoice_count=10,
        pending_approvals=2,
        exceptions=1,
        aging=AgingBuckets(aging_0_30=5, aging_30_60=3, aging_60_plus=2),
        dpo=22.5,
        exposure_usd="12345.67",
    )
    d = p.to_dict()
    assert d == {
        "period": "2026-05",
        "invoice_count": 10,
        "pending_approvals": 2,
        "exceptions": 1,
        "aging_0_30": 5,
        "aging_30_60": 3,
        "aging_60_plus": 2,
        "dpo": 22.5,
        "exposure_usd": "12345.67",
    }
