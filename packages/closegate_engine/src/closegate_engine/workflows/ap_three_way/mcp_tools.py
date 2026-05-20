"""FastMCP wiring for the AP 3-way match workflow (M3.1).

Exposes the seven AP tools declared in
:mod:`closegate_engine.workflows.ap_three_way.tools` (the tier-registered
stubs) as actual MCP-callable implementations. The stubs in ``tools.py``
remain the canonical contract — they record tier + idempotency metadata
in the ``closegate_policy.tiers`` registry; this module supplies the
runtime behavior.

Wiring: ``build_app()`` in :mod:`closegate_engine.mcp_server.server`
calls :func:`register_ap_tools` after the recon tools are registered,
so a single MCP server hosts both workflows.

Tier enforcement is light here on purpose — the production SoD/HITL
routing belongs in the gate (``closegate_policy.gate``). These wrappers
do the simplest possible enforcement (distinct-actor checks for T2/T3)
and route via approval envelopes the same way the recon tools do, so
adopters can hook into the same pattern.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from ulid import new as new_ulid

from closegate_policy.clock import gate_now_utc

from closegate_engine.config import EngineSettings
from closegate_engine.mcp_server.auth import resolve_actor
from closegate_engine.store import db as dbmod
from closegate_engine.workflows.ap_three_way.matchers import ThreeWayMatcher
from closegate_engine.workflows.ap_three_way.models import (
    Invoice,
    InvoiceState,
    PaymentRun,
    PaymentRunState,
    ThreeWayMatch,
)
from closegate_engine.workflows.ap_three_way.repos import (
    GoodsReceiptRepo,
    InvoiceRepo,
    PaymentRunRepo,
    POrepo,
    ThreeWayMatchRepo,
    VendorMasterRepo,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ulid() -> str:
    return str(new_ulid())


def _approval_envelope(
    *, reason: str, rule_text: str, tier: str, blocked_actor: str
) -> dict[str, Any]:
    """Standard envelope for a T2/T3 SoD violation."""
    return {
        "requires_human_approval": True,
        "policy_violation": {
            "reason": reason,
            "rule_text": rule_text,
            "rule_source": "policy.yaml#ap_three_way.sod",
            "tier": tier,
            "blocked_actor": blocked_actor,
        },
    }


def _model_summary(record: Any) -> dict[str, Any]:
    """Pydantic record → JSON-safe dict (Decimals serialize to strings)."""
    return record.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_ap_tools(app, settings: EngineSettings) -> None:
    """Register all seven AP tools on a FastMCP app.

    ``settings`` is closed-over so each tool opens its own short-lived DB
    connection. This mirrors the recon tools' pattern.
    """

    # -----------------------------------------------------------------
    # T0 — read / propose
    # -----------------------------------------------------------------

    @app.tool()
    def ap_ingest_invoice(invoice_payload: dict[str, Any]) -> dict[str, Any]:
        """Ingest a vendor invoice (T0; insert-only).

        Pass a fully-formed Invoice payload (PDF parsing is adopter-specific
        and lives behind their own ingestion adapter; this tool persists what
        the parser produced).

        Idempotent on ``invoice_id`` — re-ingesting upserts.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            inv = Invoice.model_validate(invoice_payload)
            with dbmod.tx(cx):
                InvoiceRepo.upsert(cx, inv)
            return {
                "ingested_by": actor.id,
                "invoice": _model_summary(inv),
            }
        finally:
            cx.close()

    @app.tool()
    def ap_propose_invoice_coding(invoice_id: str) -> dict[str, Any]:
        """LLM proposes a GL-account coding per invoice line (T0).

        The default heuristic copies any existing ``gl_account_code`` through
        and leaves blanks for the LLM caller to fill via a follow-up
        ``ap_confirm_invoice_coding`` call. Real adopters replace this with
        their categorization policy (often: vendor → category → GL account
        lookup table).
        """
        resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            inv = InvoiceRepo.get(cx, invoice_id)
            if inv is None:
                return {"error": f"Invoice not found: {invoice_id}"}
            return {
                "invoice_id": invoice_id,
                "proposed_codings": [
                    {
                        "line_no": line.line_no,
                        "sku": line.sku,
                        "description": line.description,
                        "current_gl_account_code": line.gl_account_code,
                    }
                    for line in inv.lines
                ],
            }
        finally:
            cx.close()

    @app.tool()
    def ap_match_three_way(
        invoice_id: str, po_id: str | None = None
    ) -> dict[str, Any]:
        """Run the deterministic three-way matcher (T0; insert-only on result).

        Loads the Invoice + (PO, GRs, VendorMaster), runs the matcher,
        persists the resulting :class:`ThreeWayMatch`, and returns the
        outcome. On a non-OK outcome the caller should route per the
        outcome enum (PRICE_VARIANCE → HITL; VENDOR_BANK_CHANGE → security
        review; etc).
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            inv = InvoiceRepo.get(cx, invoice_id)
            if inv is None:
                return {"error": f"Invoice not found: {invoice_id}"}

            resolved_po_id = po_id or inv.po_id
            po = POrepo.get(cx, resolved_po_id) if resolved_po_id else None
            grs = GoodsReceiptRepo.list_by_po(cx, resolved_po_id) if resolved_po_id else []
            vm = VendorMasterRepo.get(cx, inv.vendor_id)

            matcher = ThreeWayMatcher()
            result: ThreeWayMatch = matcher.match(
                invoice=inv,
                po=po,
                goods_receipts=grs,
                vendor_master=vm,
                match_id=_ulid(),
                proposed_by=actor.id,
            )
            with dbmod.tx(cx):
                ThreeWayMatchRepo.insert(cx, result)
            return {"match": _model_summary(result)}
        finally:
            cx.close()

    # -----------------------------------------------------------------
    # T1 — reversible
    # -----------------------------------------------------------------

    @app.tool()
    def ap_confirm_invoice_coding(
        invoice_id: str, rationale: str | None = None
    ) -> dict[str, Any]:
        """Confirm proposed codings for an invoice (T1; reversible).

        Moves the invoice from RECEIVED → CODED. No SoD enforcement —
        coding is a reversible classification step.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            inv = InvoiceRepo.get(cx, invoice_id)
            if inv is None:
                return {"error": f"Invoice not found: {invoice_id}"}
            inv.state = InvoiceState.CODED
            with dbmod.tx(cx):
                InvoiceRepo.upsert(cx, inv)
            return {
                "invoice_id": invoice_id,
                "state": inv.state.value,
                "confirmed_by": actor.id,
                "rationale": rationale,
            }
        finally:
            cx.close()

    # -----------------------------------------------------------------
    # T2 — HITL required
    # -----------------------------------------------------------------

    @app.tool()
    def ap_approve_invoice_for_payment(
        invoice_id: str, rationale: str
    ) -> dict[str, Any]:
        """Approve an invoice for payment (T2; approver ≠ PO requestor).

        SoD: the actor calling this tool must differ from the actor on the
        underlying PO's ``requested_by`` field. Returns an approval-envelope
        violation if not.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            inv = InvoiceRepo.get(cx, invoice_id)
            if inv is None:
                return {"error": f"Invoice not found: {invoice_id}"}

            po = POrepo.get(cx, inv.po_id) if inv.po_id else None
            if po is not None and actor.id == po.requested_by:
                return _approval_envelope(
                    reason="approver_equals_requestor",
                    rule_text=(
                        "AP invoice approver must differ from the PO requestor "
                        "(segregation of duties)."
                    ),
                    tier="T2",
                    blocked_actor=actor.id,
                )

            inv.state = InvoiceState.APPROVED_FOR_PAYMENT
            with dbmod.tx(cx):
                InvoiceRepo.upsert(cx, inv)
            return {
                "invoice_id": invoice_id,
                "state": inv.state.value,
                "approved_by": actor.id,
                "rationale": rationale,
            }
        finally:
            cx.close()

    @app.tool()
    def ap_propose_payment_run(
        invoice_ids: list[str], target_settlement_date: str | None = None
    ) -> dict[str, Any]:
        """Group approved invoices into a payment batch (T2; preparer role).

        Validates every invoice is APPROVED_FOR_PAYMENT, sums the total in
        each currency, persists a DRAFT PaymentRun.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            invoices: list[Invoice] = []
            for iid in invoice_ids:
                inv = InvoiceRepo.get(cx, iid)
                if inv is None:
                    return {"error": f"Invoice not found: {iid}"}
                if inv.state != InvoiceState.APPROVED_FOR_PAYMENT:
                    return {
                        "error": (
                            f"Invoice {iid} is in state {inv.state.value}; "
                            f"must be APPROVED_FOR_PAYMENT before payment-run inclusion."
                        )
                    }
                invoices.append(inv)

            currencies = {inv.currency for inv in invoices}
            if len(currencies) != 1:
                return {
                    "error": (
                        "All invoices in a payment run must share a currency; "
                        f"got {sorted(currencies)}."
                    )
                }
            currency = currencies.pop()
            total = sum((inv.total for inv in invoices), Decimal(0))

            target_dt: datetime | None = None
            if target_settlement_date:
                target_dt = datetime.fromisoformat(target_settlement_date)

            entity_id = invoices[0].entity_id if invoices else None
            pr = PaymentRun(
                payment_run_id=_ulid(),
                invoice_ids=invoice_ids,
                requested_by=actor.id,
                state=PaymentRunState.DRAFT,
                total_amount=total,
                currency=currency,
                target_settlement_date=target_dt,
                entity_id=entity_id,
            )
            with dbmod.tx(cx):
                PaymentRunRepo.upsert(cx, pr)
            return {"payment_run": _model_summary(pr)}
        finally:
            cx.close()

    # -----------------------------------------------------------------
    # T3 — dual-HITL (irreversible after settlement)
    # -----------------------------------------------------------------

    @app.tool()
    def ap_approve_payment_run(
        payment_run_id: str, rationale: str
    ) -> dict[str, Any]:
        """Approve a payment run (T2 → APPROVED; approver ≠ requestor).

        Distinct from the T2 ``ap_propose_payment_run``: the proposer
        builds the batch; a different actor approves it. Submission
        (T3) is yet a third actor.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            pr = PaymentRunRepo.get(cx, payment_run_id)
            if pr is None:
                return {"error": f"Payment run not found: {payment_run_id}"}
            if pr.state != PaymentRunState.DRAFT:
                return {
                    "error": (
                        f"Payment run is {pr.state.value}; expected DRAFT."
                    )
                }
            if actor.id == pr.requested_by:
                return _approval_envelope(
                    reason="approver_equals_requestor",
                    rule_text=(
                        "Payment-run approver must differ from the requestor "
                        "(segregation of duties)."
                    ),
                    tier="T2",
                    blocked_actor=actor.id,
                )
            pr.state = PaymentRunState.APPROVED
            pr.approved_by = actor.id
            pr.rationale = rationale
            with dbmod.tx(cx):
                PaymentRunRepo.upsert(cx, pr)
            return {"payment_run": _model_summary(pr)}
        finally:
            cx.close()

    @app.tool()
    def ap_submit_payment_run(
        payment_run_id: str, rationale: str
    ) -> dict[str, Any]:
        """Submit a payment run to the bank / ACH (T3; dual-HITL).

        SoD: the submitter must differ from BOTH the requestor and the
        approver. The classic ``requestor ≠ approver ≠ payer`` pattern.

        Irreversible after settlement — the gate refuses any submission
        that would collapse to a single human.
        """
        actor = resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            pr = PaymentRunRepo.get(cx, payment_run_id)
            if pr is None:
                return {"error": f"Payment run not found: {payment_run_id}"}
            if pr.state != PaymentRunState.APPROVED:
                return {
                    "error": (
                        f"Payment run is {pr.state.value}; expected APPROVED."
                    )
                }
            if actor.id == pr.requested_by or actor.id == pr.approved_by:
                return _approval_envelope(
                    reason="payer_overlaps_requestor_or_approver",
                    rule_text=(
                        "Payment submitter must differ from BOTH the requestor "
                        "and the approver (dual SoD)."
                    ),
                    tier="T3",
                    blocked_actor=actor.id,
                )
            pr.state = PaymentRunState.SUBMITTED
            pr.submitted_by = actor.id
            pr.submitted_at = gate_now_utc()
            pr.rationale = rationale
            with dbmod.tx(cx):
                PaymentRunRepo.upsert(cx, pr)
            return {"payment_run": _model_summary(pr)}
        finally:
            cx.close()
