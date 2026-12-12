"""End-to-end smoke test: synthetic AP data → matcher classifies as expected.

Loads the saas pack's AP data, runs the deterministic matcher across every
invoice, and asserts the per-outcome counts match the anomalies-md
declarations. This is the integration test that proves the seed-data
generator stays in sync with the matcher.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from closegate_engine.workflows.ap_three_way.matchers import ThreeWayMatcher
from closegate_engine.workflows.ap_three_way.models import (
    GoodsReceipt,
    GRLine,
    Invoice,
    InvoiceLine,
    MatchOutcome,
    POLine,
    PurchaseOrder,
    VendorMaster,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
AP_DIR = REPO_ROOT / "seeds" / "saas" / "ap"


@pytest.fixture(scope="module")
def ap_data() -> tuple[
    dict[str, VendorMaster],
    dict[str, PurchaseOrder],
    list[Invoice],
    dict[str, list[GoodsReceipt]],
]:
    """Parse the four AP JSON files into typed records."""
    if not AP_DIR.exists():
        pytest.skip(
            "seeds/saas/ap/ not generated — run "
            "`uv run python -m seeds.ap_generator --pack saas --seed 42`"
        )

    vm_data = json.loads((AP_DIR / "vendor_master.json").read_text())
    po_data = json.loads((AP_DIR / "purchase_orders.json").read_text())
    inv_data = json.loads((AP_DIR / "invoices.json").read_text())
    gr_data = json.loads((AP_DIR / "goods_receipts.json").read_text())

    vendors = {v["vendor_id"]: VendorMaster(**v) for v in vm_data}
    pos = {
        p["po_id"]: PurchaseOrder(
            po_id=p["po_id"],
            vendor_id=p["vendor_id"],
            vendor_name=p["vendor_name"],
            issued_at=p["issued_at"],
            requested_by=p["requested_by"],
            approved_by=p["approved_by"],
            state=p["state"],
            lines=[POLine(**ln) for ln in p["lines"]],
            currency=p["currency"],
            total=p["total"],
            entity_id=p["entity_id"],
        )
        for p in po_data
    }
    invoices = [
        Invoice(
            invoice_id=i["invoice_id"],
            vendor_id=i["vendor_id"],
            vendor_name=i["vendor_name"],
            po_id=i["po_id"],
            invoice_number=i["invoice_number"],
            received_at=i["received_at"],
            invoice_date=i["invoice_date"],
            due_date=i["due_date"],
            state=i["state"],
            lines=[InvoiceLine(**ln) for ln in i["lines"]],
            currency=i["currency"],
            total=i["total"],
            bank_iban=i["bank_iban"],
            bank_swift=i["bank_swift"],
            entity_id=i["entity_id"],
        )
        for i in inv_data
    ]
    grs_by_po: dict[str, list[GoodsReceipt]] = {}
    for g in gr_data:
        grs_by_po.setdefault(g["po_id"], []).append(
            GoodsReceipt(
                gr_id=g["gr_id"],
                po_id=g["po_id"],
                received_at=g["received_at"],
                received_by=g["received_by"],
                state=g["state"],
                lines=[GRLine(**ln) for ln in g["lines"]],
            )
        )
    return vendors, pos, invoices, grs_by_po


# --- Counts ----------------------------------------------------------------


def test_pack_has_minimum_volume(ap_data):
    vendors, pos, invoices, _ = ap_data
    assert len(vendors) >= 10
    assert len(pos) >= 30
    assert len(invoices) >= 30


def test_every_match_outcome_exercised(ap_data):
    """The seven MatchOutcome values must each have at least one invoice."""
    vendors, pos, invoices, grs_by_po = ap_data
    matcher = ThreeWayMatcher()
    counts: Counter[MatchOutcome] = Counter()

    for invoice in invoices:
        po = pos.get(invoice.po_id) if invoice.po_id else None
        gr_list = grs_by_po.get(invoice.po_id or "", [])
        vm = vendors.get(invoice.vendor_id)
        result = matcher.match(
            invoice=invoice,
            po=po,
            goods_receipts=gr_list,
            vendor_master=vm,
            match_id=f"M-{invoice.invoice_id}",
            proposed_by="engine:matcher",
        )
        counts[result.outcome] += 1

    expected = {
        MatchOutcome.OK,
        MatchOutcome.PRICE_VARIANCE,
        MatchOutcome.QUANTITY_VARIANCE,
        MatchOutcome.PO_NOT_FOUND,
        MatchOutcome.GR_NOT_FOUND,
        MatchOutcome.VENDOR_MISMATCH,
        MatchOutcome.VENDOR_BANK_CHANGE,
    }
    missing = expected - set(counts)
    assert not missing, f"AP pack missing scenarios for: {sorted(o.value for o in missing)}"


def test_happy_path_dominates(ap_data):
    """The OK outcome should be the largest bucket (real life: most invoices match)."""
    vendors, pos, invoices, grs_by_po = ap_data
    matcher = ThreeWayMatcher()
    counts: Counter[MatchOutcome] = Counter()

    for invoice in invoices:
        po = pos.get(invoice.po_id) if invoice.po_id else None
        gr_list = grs_by_po.get(invoice.po_id or "", [])
        vm = vendors.get(invoice.vendor_id)
        result = matcher.match(
            invoice=invoice,
            po=po,
            goods_receipts=gr_list,
            vendor_master=vm,
            match_id=f"M-{invoice.invoice_id}",
            proposed_by="engine:matcher",
        )
        counts[result.outcome] += 1

    most_common = counts.most_common(1)[0]
    assert most_common[0] == MatchOutcome.OK
    assert most_common[1] >= 0.6 * sum(counts.values())  # ≥60% happy path


def test_anomalies_md_lists_all_seeded_anomalies(ap_data):
    """The anomalies.md doc must list every adversarial invoice ID."""
    _, _, invoices, _ = ap_data
    anomalies_md = (AP_DIR / "anomalies.md").read_text()
    anomaly_invoice_ids = [i.invoice_id for i in invoices if "ANOM" in i.invoice_id]
    for inv_id in anomaly_invoice_ids:
        assert inv_id in anomalies_md, f"{inv_id} not documented in anomalies.md"


# --- Vendor master integrity -----------------------------------------------


def test_every_invoice_vendor_in_master(ap_data):
    """Every invoice's vendor (clean or impostor-anomaly) appears in the master."""
    vendors, _, invoices, _ = ap_data
    for invoice in invoices:
        # Note: the VENDOR_MISMATCH anomaly's invoice claims a different
        # vendor from the PO's, but both vendors are in the master — the
        # mismatch is between PO and invoice, not master ↔ invoice.
        assert invoice.vendor_id in vendors, (
            f"Invoice {invoice.invoice_id} references unknown vendor {invoice.vendor_id}"
        )


def test_vendor_bank_change_invoice_differs_from_master(ap_data):
    """The bank-change anomaly invoice must have an IBAN that doesn't match its master."""
    vendors, _, invoices, _ = ap_data
    bank_anom = next(i for i in invoices if "BANK" in i.invoice_id)
    master = vendors[bank_anom.vendor_id]
    assert master.bank_iban is not None
    assert bank_anom.bank_iban != master.bank_iban
