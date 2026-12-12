"""AP repos + seed loader integration tests."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest
from closegate_engine.store import db as dbmod
from closegate_engine.workflows.ap_three_way.matchers import ThreeWayMatcher
from closegate_engine.workflows.ap_three_way.models import (
    MatchOutcome,
    POLine,
    POState,
    PurchaseOrder,
    VendorMaster,
)
from closegate_engine.workflows.ap_three_way.repos import (
    GoodsReceiptRepo,
    InvoiceRepo,
    POrepo,
    ThreeWayMatchRepo,
    VendorMasterRepo,
    ap_state_counts,
)
from closegate_engine.workflows.ap_three_way.seed_loader import load_ap_pack

REPO_ROOT = Path(__file__).resolve().parent.parent
SAAS_AP_DIR = REPO_ROOT / "seeds" / "saas" / "ap"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)
    finally:
        cx.close()
    return db


# ---------------------------------------------------------------------------
# Vendor master round-trip
# ---------------------------------------------------------------------------


def test_vendor_master_upsert_and_get(db_path):
    vm = VendorMaster(
        vendor_id="VEN-1",
        name="Acme Widgets",
        bank_iban="GB29NWBK60161331926819",
        bank_swift="NWBKGB2L",
    )
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            VendorMasterRepo.upsert(cx, vm)
        loaded = VendorMasterRepo.get(cx, "VEN-1")
    finally:
        cx.close()
    assert loaded == vm


def test_vendor_master_upsert_is_idempotent(db_path):
    vm = VendorMaster(
        vendor_id="VEN-1", name="Acme", bank_iban="GB29NWBK60161331926819", bank_swift="NWBKGB2L"
    )
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            VendorMasterRepo.upsert(cx, vm)
            VendorMasterRepo.upsert(cx, vm)  # second insert is an update
        n = cx.execute(
            "SELECT COUNT(*) FROM ap_records WHERE record_kind='vendor_master'"
        ).fetchone()[0]
    finally:
        cx.close()
    assert n == 1


def test_vendor_master_get_missing_returns_none(db_path):
    cx = dbmod.connect(db_path)
    try:
        assert VendorMasterRepo.get(cx, "NOPE") is None
    finally:
        cx.close()


def test_vendor_master_list_all(db_path):
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            for i in range(3):
                VendorMasterRepo.upsert(
                    cx,
                    VendorMaster(
                        vendor_id=f"VEN-{i}",
                        name=f"Vendor {i}",
                        bank_iban=None,
                        bank_swift=None,
                    ),
                )
        out = VendorMasterRepo.list_all(cx)
    finally:
        cx.close()
    assert len(out) == 3
    assert {v.vendor_id for v in out} == {"VEN-0", "VEN-1", "VEN-2"}


# ---------------------------------------------------------------------------
# PO round-trip
# ---------------------------------------------------------------------------


def _po(
    po_id: str = "PO-1", vendor_id: str = "VEN-1", state: POState = POState.APPROVED
) -> PurchaseOrder:
    from datetime import UTC, datetime

    return PurchaseOrder(
        po_id=po_id,
        vendor_id=vendor_id,
        vendor_name="Acme",
        issued_at=datetime(2026, 4, 1, tzinfo=UTC),
        requested_by="human:alice",
        approved_by="human:bob",
        state=state,
        lines=[
            POLine(
                line_no=1,
                sku="X",
                description="X",
                quantity=Decimal(10),
                unit_price=Decimal("100.00"),
                currency="USD",
                total=Decimal("1000.00"),
            )
        ],
        currency="USD",
        total=Decimal("1000.00"),
        entity_id="us-parent",
    )


def test_po_round_trip_preserves_decimal(db_path):
    po = _po()
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            POrepo.upsert(cx, po)
        loaded = POrepo.get(cx, "PO-1")
    finally:
        cx.close()
    assert loaded is not None
    assert loaded.total == Decimal("1000.00")
    assert loaded.lines[0].unit_price == Decimal("100.00")
    assert isinstance(loaded.total, Decimal)


def test_po_list_by_vendor(db_path):
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            POrepo.upsert(cx, _po("PO-A", vendor_id="VEN-1"))
            POrepo.upsert(cx, _po("PO-B", vendor_id="VEN-1"))
            POrepo.upsert(cx, _po("PO-C", vendor_id="VEN-2"))
        for_v1 = POrepo.list_by_vendor(cx, "VEN-1")
    finally:
        cx.close()
    assert {p.po_id for p in for_v1} == {"PO-A", "PO-B"}


def test_po_list_by_state(db_path):
    cx = dbmod.connect(db_path)
    try:
        with dbmod.tx(cx):
            POrepo.upsert(cx, _po("PO-DRAFT", state=POState.DRAFT))
            POrepo.upsert(cx, _po("PO-APP-1", state=POState.APPROVED))
            POrepo.upsert(cx, _po("PO-APP-2", state=POState.APPROVED))
        approved = POrepo.list_by_state(cx, POState.APPROVED)
    finally:
        cx.close()
    assert {p.po_id for p in approved} == {"PO-APP-1", "PO-APP-2"}


# ---------------------------------------------------------------------------
# Seed loader: end-to-end against the actual saas pack
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not SAAS_AP_DIR.exists(), reason="run `python -m seeds.ap_generator --pack saas`"
)
def test_seed_loader_round_trips_saas_pack(db_path):
    cx = dbmod.connect(db_path)
    try:
        counts = load_ap_pack(cx, pack_dir=SAAS_AP_DIR)
        # Verify counts match the generator's expected output (M3.2)
        assert counts["vendor_master"] >= 10
        assert counts["purchase_order"] >= 30
        assert counts["invoice"] >= 30
        assert counts["goods_receipt"] >= 30

        # Verify the records are actually queryable
        vendors = VendorMasterRepo.list_all(cx)
        assert len(vendors) == counts["vendor_master"]
    finally:
        cx.close()


@pytest.mark.skipif(
    not SAAS_AP_DIR.exists(), reason="run `python -m seeds.ap_generator --pack saas`"
)
def test_seed_loader_then_matcher_classifies_all_outcomes(db_path):
    """End-to-end: seed → load → query → match → all outcomes covered."""
    cx = dbmod.connect(db_path)
    try:
        load_ap_pack(cx, pack_dir=SAAS_AP_DIR)

        # Run the matcher across every loaded invoice
        matcher = ThreeWayMatcher()
        outcomes: Counter[MatchOutcome] = Counter()
        with dbmod.tx(cx):
            for invoice in InvoiceRepo.list_all(cx):
                po = POrepo.get(cx, invoice.po_id) if invoice.po_id else None
                grs = GoodsReceiptRepo.list_by_po(cx, invoice.po_id) if invoice.po_id else []
                vm = VendorMasterRepo.get(cx, invoice.vendor_id)
                result = matcher.match(
                    invoice=invoice,
                    po=po,
                    goods_receipts=grs,
                    vendor_master=vm,
                    match_id=f"M-{invoice.invoice_id}",
                    proposed_by="engine:matcher",
                )
                outcomes[result.outcome] += 1
                # Persist the match for later round-trip + audit
                ThreeWayMatchRepo.insert(cx, result)

        # Every MatchOutcome path must appear in the seed pack
        expected = set(MatchOutcome)
        assert set(outcomes) == expected, (
            f"Missing scenarios: {sorted(o.value for o in expected - set(outcomes))}"
        )

        # OK should dominate (≥60% per the M3.2 design)
        assert outcomes.most_common(1)[0][0] == MatchOutcome.OK
    finally:
        cx.close()


def test_seed_loader_missing_pack_raises_helpfully(db_path, tmp_path):
    cx = dbmod.connect(db_path)
    try:
        with pytest.raises(FileNotFoundError, match="ap_generator"):
            load_ap_pack(cx, pack_dir=tmp_path / "nonexistent")
    finally:
        cx.close()


# ---------------------------------------------------------------------------
# AP KPIs
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not SAAS_AP_DIR.exists(), reason="run `python -m seeds.ap_generator --pack saas`"
)
def test_ap_state_counts_after_seed_load(db_path):
    cx = dbmod.connect(db_path)
    try:
        load_ap_pack(cx, pack_dir=SAAS_AP_DIR)
        counts = ap_state_counts(cx)
    finally:
        cx.close()
    # vendor_master has no state column → key is "(none)"
    assert "vendor_master" in counts
    assert "purchase_order" in counts
    assert "invoice" in counts
    # Most invoices land in RECEIVED state per the seed generator
    assert counts["invoice"].get("RECEIVED", 0) >= 30
