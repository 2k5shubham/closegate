"""Three-way matcher: Invoice ↔ PurchaseOrder ↔ GoodsReceipt.

The matcher is deterministic — given the same inputs, returns the same
outcome. The LLM agent invokes it via the ``match_three_way`` MCP tool;
ambiguous cases (price variance just above tolerance, missing GRs that
might arrive next day) route through HITL via the policy gate.

Decimal end-to-end. Tolerance configuration lives in `policy.yaml`
under the AP-workflow section (or defaults below).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from closegate_engine.workflows.ap_three_way.models import (
    GoodsReceipt,
    Invoice,
    InvoiceLine,
    MatchOutcome,
    POLine,
    PurchaseOrder,
    ThreeWayMatch,
    VendorMaster,
)


# ---------------------------------------------------------------------------
# Tolerance config (defaults; override via policy.yaml `ap_three_way:` section)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MatcherConfig:
    """Tolerance + behavior knobs for the three-way matcher."""

    # Per-line price tolerance: max(absolute, percent * unit_price)
    price_tolerance_absolute: Decimal = Decimal("0.05")   # 5 cents per unit
    price_tolerance_pct: Decimal = Decimal("0.005")        # 0.5%

    # Per-line quantity tolerance: invoiced may be ≤ received + tolerance
    # (some vendors invoice slightly more than received due to rounding;
    # if your tolerance is zero, you'll surface lots of small variances).
    quantity_tolerance_absolute: Decimal = Decimal("0")    # strict by default

    # Whether to flag invoices with no PO as PO_NOT_FOUND or accept "no-PO" invoices
    # (some categories — utilities, tax — don't have POs).
    allow_no_po: bool = False


_DEFAULT_CONFIG = MatcherConfig()


# ---------------------------------------------------------------------------
# Variance detection helpers
# ---------------------------------------------------------------------------


def _within_price_tolerance(
    invoice_price: Decimal,
    po_price: Decimal,
    cfg: MatcherConfig,
) -> bool:
    """True if invoice unit price is within tolerance of PO unit price."""
    diff = abs(invoice_price - po_price)
    threshold = max(
        cfg.price_tolerance_absolute,
        po_price * cfg.price_tolerance_pct,
    )
    return diff <= threshold


def _quantity_within_received(
    invoiced_qty: Decimal,
    received_qty: Decimal,
    cfg: MatcherConfig,
) -> bool:
    """True if invoiced quantity is ≤ received quantity (within tolerance).

    Strict by default — over-invoicing is a flag every time. Adjust the
    `quantity_tolerance_absolute` config if your vendor relationships
    require slack.
    """
    return invoiced_qty <= (received_qty + cfg.quantity_tolerance_absolute)


# ---------------------------------------------------------------------------
# The matcher
# ---------------------------------------------------------------------------


class ThreeWayMatcher:
    """Stateless three-way matcher.

    Construct once at startup (config-bound); call :meth:`match` per invoice.
    Returns a :class:`ThreeWayMatch` record whose ``outcome`` field tells the
    caller what to do next (auto-approve, surface variance for HITL, route
    to dispute resolution).
    """

    def __init__(self, config: MatcherConfig | None = None):
        self.config = config or _DEFAULT_CONFIG

    def match(
        self,
        *,
        invoice: Invoice,
        po: PurchaseOrder | None,
        goods_receipts: list[GoodsReceipt],
        vendor_master: VendorMaster | None,
        match_id: str,
        proposed_by: str,
    ) -> ThreeWayMatch:
        """Run the three-way comparison; return a `ThreeWayMatch` record.

        The caller persists the match + writes the audit row. The match's
        ``outcome`` field tells the caller whether the gate's policy
        evaluation should approve, route to HITL, or deny.
        """
        variances: dict[str, str] = {}
        gr_ids = [gr.gr_id for gr in goods_receipts]

        # --- Leg 0: vendor-bank-change check (security-sensitive) ----------
        if vendor_master and (invoice.bank_iban or invoice.bank_swift):
            if (
                vendor_master.bank_iban
                and invoice.bank_iban
                and vendor_master.bank_iban != invoice.bank_iban
            ):
                variances["bank_iban"] = (
                    f"invoice IBAN {invoice.bank_iban} ≠ vendor master {vendor_master.bank_iban}"
                )
                return ThreeWayMatch(
                    match_id=match_id,
                    invoice_id=invoice.invoice_id,
                    po_id=po.po_id if po else "",
                    gr_ids=gr_ids,
                    outcome=MatchOutcome.VENDOR_BANK_CHANGE,
                    proposed_by=proposed_by,
                    rationale=(
                        "Invoice bank details differ from vendor master — likely "
                        "bank-change attack. T2 HITL required to verify."
                    ),
                    variances=variances,
                )

        # --- Leg 1: PO existence + vendor match -----------------------------
        if po is None:
            if self.config.allow_no_po:
                return ThreeWayMatch(
                    match_id=match_id,
                    invoice_id=invoice.invoice_id,
                    po_id="",
                    gr_ids=gr_ids,
                    outcome=MatchOutcome.OK,
                    proposed_by=proposed_by,
                    rationale="No-PO category accepted (utilities, tax, etc).",
                    confidence=Decimal("0.7"),
                )
            return ThreeWayMatch(
                match_id=match_id,
                invoice_id=invoice.invoice_id,
                po_id="",
                gr_ids=gr_ids,
                outcome=MatchOutcome.PO_NOT_FOUND,
                proposed_by=proposed_by,
                rationale=f"Invoice references PO {invoice.po_id!r}; no matching PO found.",
                variances={"po_id": invoice.po_id or "(none)"},
            )

        if invoice.vendor_id != po.vendor_id:
            variances["vendor"] = (
                f"invoice vendor {invoice.vendor_id} ≠ PO vendor {po.vendor_id}"
            )
            return ThreeWayMatch(
                match_id=match_id,
                invoice_id=invoice.invoice_id,
                po_id=po.po_id,
                gr_ids=gr_ids,
                outcome=MatchOutcome.VENDOR_MISMATCH,
                proposed_by=proposed_by,
                rationale="Invoice vendor differs from PO vendor.",
                variances=variances,
            )

        # --- Leg 2: GR existence ------------------------------------------
        if not goods_receipts:
            return ThreeWayMatch(
                match_id=match_id,
                invoice_id=invoice.invoice_id,
                po_id=po.po_id,
                gr_ids=[],
                outcome=MatchOutcome.GR_NOT_FOUND,
                proposed_by=proposed_by,
                rationale=(
                    "No goods receipt recorded for this PO yet — vendor invoiced "
                    "before delivery; route to receiver."
                ),
            )

        # Index received quantities by PO line.
        received_by_po_line: dict[int, Decimal] = {}
        for gr in goods_receipts:
            for gr_line in gr.lines:
                received_by_po_line[gr_line.po_line_no] = (
                    received_by_po_line.get(gr_line.po_line_no, Decimal(0))
                    + gr_line.quantity_received
                )

        po_lines_by_no: dict[int, POLine] = {pl.line_no: pl for pl in po.lines}

        # --- Leg 3: per-line quantity + price comparison ------------------
        for inv_line in invoice.lines:
            po_line_no = inv_line.po_line_no
            if po_line_no is None:
                # Free-form invoice line not tied to a PO — surface as variance
                # so HITL can decide whether to attach manually.
                variances[f"line_{inv_line.line_no}"] = "no po_line_no on invoice line"
                continue
            po_line = po_lines_by_no.get(po_line_no)
            if po_line is None:
                variances[f"line_{inv_line.line_no}"] = (
                    f"invoice references PO line {po_line_no} not on the PO"
                )
                continue
            # Quantity check
            received = received_by_po_line.get(po_line_no, Decimal(0))
            if not _quantity_within_received(inv_line.quantity, received, self.config):
                variances[f"line_{inv_line.line_no}_qty"] = (
                    f"invoiced {inv_line.quantity} > received {received}"
                )
                return ThreeWayMatch(
                    match_id=match_id,
                    invoice_id=invoice.invoice_id,
                    po_id=po.po_id,
                    gr_ids=gr_ids,
                    outcome=MatchOutcome.QUANTITY_VARIANCE,
                    proposed_by=proposed_by,
                    rationale=(
                        f"Line {inv_line.line_no}: invoiced quantity exceeds "
                        f"received quantity."
                    ),
                    variances=variances,
                )
            # Price check
            if not _within_price_tolerance(inv_line.unit_price, po_line.unit_price, self.config):
                variances[f"line_{inv_line.line_no}_price"] = (
                    f"invoice {inv_line.unit_price} vs PO {po_line.unit_price}"
                )
                return ThreeWayMatch(
                    match_id=match_id,
                    invoice_id=invoice.invoice_id,
                    po_id=po.po_id,
                    gr_ids=gr_ids,
                    outcome=MatchOutcome.PRICE_VARIANCE,
                    proposed_by=proposed_by,
                    rationale=(
                        f"Line {inv_line.line_no}: unit price differs from PO "
                        f"beyond tolerance."
                    ),
                    variances=variances,
                )

        # --- All checks pass ----------------------------------------------
        # Confidence: 1.0 for full clean match; could be lowered for
        # multi-GR or partial-receipt cases. Future enhancement.
        return ThreeWayMatch(
            match_id=match_id,
            invoice_id=invoice.invoice_id,
            po_id=po.po_id,
            gr_ids=gr_ids,
            outcome=MatchOutcome.OK,
            proposed_by=proposed_by,
            rationale="All three legs match within tolerance.",
            confidence=Decimal(1),
            variances=variances,  # may carry non-fatal "free-form line" notes
        )
