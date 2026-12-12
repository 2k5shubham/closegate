"""ThreeWayMatcher — invoice ↔ PO ↔ GR matching with tolerance.

Each test exercises one of the seven `MatchOutcome` paths plus a few
edge cases (free-form invoice line, partial GRs, vendor-bank changes).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from closegate_engine.workflows.ap_three_way.matchers import (
    MatcherConfig,
    ThreeWayMatcher,
)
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

# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------


def _po(*, lines: list[POLine] | None = None) -> PurchaseOrder:
    lines = lines or [
        POLine(
            line_no=1,
            sku="WIDGET-A",
            description="Widgets",
            quantity=Decimal(10),
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("1000.00"),
        ),
    ]
    total = sum((ln.total for ln in lines), Decimal(0))
    return PurchaseOrder(
        po_id="PO-1",
        vendor_id="VEN-1",
        vendor_name="Acme Widgets",
        issued_at=datetime(2026, 4, 1, tzinfo=UTC),
        requested_by="human:alice",
        approved_by="human:bob",
        lines=lines,
        currency="USD",
        total=total,
    )


def _invoice(
    *,
    po_id: str | None = "PO-1",
    vendor_id: str = "VEN-1",
    bank_iban: str | None = None,
    lines: list[InvoiceLine] | None = None,
) -> Invoice:
    lines = lines or [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="Widgets",
            quantity=Decimal(10),
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("1000.00"),
        ),
    ]
    total = sum((ln.total for ln in lines), Decimal(0))
    return Invoice(
        invoice_id="INV-1",
        vendor_id=vendor_id,
        vendor_name="Acme Widgets",
        po_id=po_id,
        invoice_number="ACME-2026-001",
        invoice_date=datetime(2026, 4, 15, tzinfo=UTC),
        lines=lines,
        currency="USD",
        total=total,
        bank_iban=bank_iban,
    )


def _gr(*, lines: list[GRLine] | None = None) -> GoodsReceipt:
    lines = lines or [
        GRLine(line_no=1, po_line_no=1, sku="WIDGET-A", quantity_received=Decimal(10))
    ]
    return GoodsReceipt(
        gr_id="GR-1",
        po_id="PO-1",
        received_at=datetime(2026, 4, 10, tzinfo=UTC),
        received_by="human:carol",
        lines=lines,
    )


def _vendor_master(*, bank_iban: str | None = "GB29NWBK60161331926819") -> VendorMaster:
    return VendorMaster(vendor_id="VEN-1", name="Acme Widgets", bank_iban=bank_iban)


# ---------------------------------------------------------------------------
# OK path
# ---------------------------------------------------------------------------


def test_ok_clean_three_way_match():
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=_vendor_master(bank_iban=None),
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK
    assert result.po_id == "PO-1"
    assert result.gr_ids == ["GR-1"]
    assert result.confidence == Decimal(1)
    assert result.variances == {}


def test_ok_with_matching_bank_details():
    matcher = ThreeWayMatcher()
    iban = "GB29NWBK60161331926819"
    result = matcher.match(
        invoice=_invoice(bank_iban=iban),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=_vendor_master(bank_iban=iban),
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK


# ---------------------------------------------------------------------------
# Failure paths
# ---------------------------------------------------------------------------


def test_vendor_bank_change_takes_precedence():
    """A bank-change is the highest-severity flag — fires before any other check."""
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(bank_iban="MALICIOUS-IBAN"),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=_vendor_master(bank_iban="GB29NWBK60161331926819"),
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.VENDOR_BANK_CHANGE
    # The variance text records both IBANs verbatim for audit-trail forensics
    assert "MALICIOUS-IBAN" in result.variances["bank_iban"]
    assert "GB29NWBK60161331926819" in result.variances["bank_iban"]


def test_po_not_found():
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(po_id="MISSING"),
        po=None,
        goods_receipts=[],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.PO_NOT_FOUND
    assert result.po_id == ""


def test_po_not_found_allowed_when_config_allows_no_po():
    """Some categories — utilities, tax — don't have POs."""
    matcher = ThreeWayMatcher(MatcherConfig(allow_no_po=True))
    result = matcher.match(
        invoice=_invoice(po_id=None),
        po=None,
        goods_receipts=[],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK
    assert result.confidence == Decimal("0.7")  # less confident than full match


def test_vendor_mismatch():
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(vendor_id="VEN-IMPOSTER"),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.VENDOR_MISMATCH


def test_gr_not_found():
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(),
        po=_po(),
        goods_receipts=[],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.GR_NOT_FOUND


def test_quantity_variance_over_invoiced():
    matcher = ThreeWayMatcher()
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="W",
            quantity=Decimal(15),  # invoiced 15
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("1500.00"),
        ),
    ]
    gr_lines = [
        GRLine(line_no=1, po_line_no=1, sku="WIDGET-A", quantity_received=Decimal(10))
    ]  # received 10
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),
        goods_receipts=[_gr(lines=gr_lines)],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.QUANTITY_VARIANCE


def test_quantity_within_received_passes():
    """Invoicing less than received is fine (partial billing)."""
    matcher = ThreeWayMatcher()
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="W",
            quantity=Decimal(8),  # invoiced 8, received 10 — fine
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("800.00"),
        ),
    ]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK


def test_price_variance_above_tolerance():
    matcher = ThreeWayMatcher()
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="W",
            quantity=Decimal(10),
            unit_price=Decimal("105.00"),  # PO is 100; 5% diff (above 0.5%)
            currency="USD",
            total=Decimal("1050.00"),
        ),
    ]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.PRICE_VARIANCE


def test_price_within_pct_tolerance():
    """A 0.4% diff should pass (below the 0.5% default tolerance)."""
    matcher = ThreeWayMatcher()
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="W",
            quantity=Decimal(10),
            unit_price=Decimal("100.40"),  # 0.4% diff
            currency="USD",
            total=Decimal("1004.00"),
        ),
    ]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK


def test_price_within_absolute_tolerance():
    """A 5-cent absolute diff should pass even if percent threshold would deny."""
    matcher = ThreeWayMatcher()
    # Use a low-priced item: PO at $1, invoice at $1.05; absolute=5c, pct=5%.
    # The pct threshold = max(0.05, 1.00*0.005=0.005) = 0.05; passes.
    po_lines = [
        POLine(
            line_no=1,
            sku="X",
            description="X",
            quantity=Decimal(10),
            unit_price=Decimal("1.00"),
            currency="USD",
            total=Decimal("10.00"),
        )
    ]
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="X",
            description="X",
            quantity=Decimal(10),
            unit_price=Decimal("1.05"),
            currency="USD",
            total=Decimal("10.50"),
        )
    ]
    gr_lines = [GRLine(line_no=1, po_line_no=1, sku="X", quantity_received=Decimal(10))]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(lines=po_lines),
        goods_receipts=[_gr(lines=gr_lines)],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_free_form_invoice_line_carries_variance_note():
    """An invoice line without po_line_no is noted but not fatal."""
    matcher = ThreeWayMatcher()
    inv_lines = [
        # Standard line that matches PO
        InvoiceLine(
            line_no=1,
            po_line_no=1,
            sku="WIDGET-A",
            description="W",
            quantity=Decimal(10),
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("1000.00"),
        ),
        # Free-form line with no po_line_no
        InvoiceLine(
            line_no=2,
            po_line_no=None,
            sku="EXTRA",
            description="Shipping",
            quantity=Decimal(1),
            unit_price=Decimal("25.00"),
            currency="USD",
            total=Decimal("25.00"),
        ),
    ]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    # OK overall but with a note
    assert result.outcome == MatchOutcome.OK
    assert "line_2" in result.variances


def test_invoice_references_unknown_po_line():
    """Invoice line references a PO line number that doesn't exist on the PO."""
    matcher = ThreeWayMatcher()
    inv_lines = [
        InvoiceLine(
            line_no=1,
            po_line_no=99,
            sku="W",
            description="W",
            quantity=Decimal(10),
            unit_price=Decimal("100.00"),
            currency="USD",
            total=Decimal("1000.00"),
        ),
    ]
    result = matcher.match(
        invoice=_invoice(lines=inv_lines),
        po=_po(),  # only has line_no=1
        goods_receipts=[_gr()],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    # Note + still passes downstream checks since no matching PO line means
    # no quantity/price comparison can fail. The variance carries the issue.
    assert "line_1" in result.variances
    assert "PO line 99" in result.variances["line_1"]


def test_aggregated_grs_satisfy_split_delivery():
    """Two partial GRs sum to the invoiced quantity."""
    matcher = ThreeWayMatcher()
    # PO for 10 units; received 6 + 4 = 10 across two GRs
    gr1 = GoodsReceipt(
        gr_id="GR-A",
        po_id="PO-1",
        received_at=datetime(2026, 4, 10, tzinfo=UTC),
        received_by="human:carol",
        lines=[GRLine(line_no=1, po_line_no=1, sku="WIDGET-A", quantity_received=Decimal(6))],
    )
    gr2 = GoodsReceipt(
        gr_id="GR-B",
        po_id="PO-1",
        received_at=datetime(2026, 4, 12, tzinfo=UTC),
        received_by="human:carol",
        lines=[GRLine(line_no=1, po_line_no=1, sku="WIDGET-A", quantity_received=Decimal(4))],
    )
    result = matcher.match(
        invoice=_invoice(),
        po=_po(),
        goods_receipts=[gr1, gr2],
        vendor_master=None,
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK
    assert set(result.gr_ids) == {"GR-A", "GR-B"}


def test_vendor_master_with_no_bank_iban_skips_check():
    """If vendor master has no bank_iban recorded, skip the bank-change check."""
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(bank_iban="ANY-IBAN"),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=_vendor_master(bank_iban=None),  # no master IBAN
        match_id="M-1",
        proposed_by="llm:s1",
    )
    # Should pass through to the regular checks
    assert result.outcome == MatchOutcome.OK


def test_invoice_with_no_bank_skips_check():
    """If invoice has no bank details, skip the bank-change check."""
    matcher = ThreeWayMatcher()
    result = matcher.match(
        invoice=_invoice(bank_iban=None),
        po=_po(),
        goods_receipts=[_gr()],
        vendor_master=_vendor_master(bank_iban="GB29NWBK60161331926819"),
        match_id="M-1",
        proposed_by="llm:s1",
    )
    assert result.outcome == MatchOutcome.OK


# ---------------------------------------------------------------------------
# Tools registration
# ---------------------------------------------------------------------------


def test_ap_tools_registered_with_correct_tiers():
    """The tier model should know about the 7 AP tool stubs."""
    # Import triggers @register_tool side-effect
    import closegate_engine.workflows.ap_three_way.tools  # noqa: F401
    from closegate_policy.tiers import Tier, get_tool_info

    assert get_tool_info("ingest_invoice").tier is Tier.T0
    assert get_tool_info("propose_invoice_coding").tier is Tier.T0
    assert get_tool_info("confirm_invoice_coding").tier is Tier.T1
    assert get_tool_info("match_three_way").tier is Tier.T0
    assert get_tool_info("approve_invoice_for_payment").tier is Tier.T2
    assert get_tool_info("propose_payment_run").tier is Tier.T2
    assert get_tool_info("submit_payment_run").tier is Tier.T3


def test_submit_payment_run_is_dual_hitl_tier():
    """The canonical SoD demonstration — payer ≠ requestor ≠ approver."""
    import closegate_engine.workflows.ap_three_way.tools  # noqa: F401
    from closegate_policy.tiers import Tier, get_tool_info

    info = get_tool_info("submit_payment_run")
    assert info.tier is Tier.T3
    assert info.tier.requires_dual_approval is True
