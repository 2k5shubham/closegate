"""AP MCP resources — read-only summarized views (M3.5).

Mirrors :mod:`closegate_engine.mcp_server.resources` for the AP workflow.
Four resources cover the UI's needs:

- ``ap://summary`` — KPI counts by record_kind + state (~300 tokens)
- ``ap://invoices`` — invoice queue with the latest match outcome joined
- ``ap://invoice/{invoice_id}`` — full Invoice + PO + GRs + ThreeWayMatch
  for the side-by-side diff view
- ``ap://kpi-history`` — last 6 periods of AP-native KPIs (invoice_count,
  pending_approvals, exceptions, aging buckets, DPO, exposure) for the
  sparkline tiles on the AP dashboard

Token discipline matches the recon resources: paginated lists, Decimal
amounts as strings on the wire, ISO 8601 timestamps with offset.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from closegate_engine.config import EngineSettings
from closegate_engine.store import db as dbmod
from closegate_engine.workflows.ap_three_way.repos import (
    GoodsReceiptRepo,
    InvoiceRepo,
    POrepo,
    ThreeWayMatchRepo,
    VendorMasterRepo,
    ap_state_counts,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _dump(payload: dict | list) -> str:
    return json.dumps(payload, indent=2, default=_json_default)


def _invoice_summary(inv) -> dict[str, Any]:
    """Compact invoice summary for the queue list."""
    return {
        "invoice_id": inv.invoice_id,
        "invoice_number": inv.invoice_number,
        "vendor_id": inv.vendor_id,
        "vendor_name": inv.vendor_name,
        "po_id": inv.po_id,
        "state": inv.state.value,
        "currency": inv.currency,
        "total": str(inv.total),
        "line_count": len(inv.lines),
        "received_at": inv.received_at.isoformat(),
        "entity_id": inv.entity_id,
    }


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


def register_ap_resources(app, settings: EngineSettings) -> None:
    """Register the three ap:// resources on a FastMCP app."""

    @app.resource("ap://summary", mime_type="application/json")
    def ap_summary() -> str:
        """KPI snapshot: record-kind × state counts + match-outcome breakdown."""
        cx = dbmod.connect(settings.db_path)
        try:
            counts = ap_state_counts(cx)
            # Match-outcome rollup (read all ThreeWayMatch payloads — small set).
            outcome_counts: dict[str, int] = {}
            rows = cx.execute(
                "SELECT payload FROM ap_records WHERE record_kind = 'three_way_match'"
            ).fetchall()
            for r in rows:
                payload = json.loads(r["payload"])
                outcome = payload.get("outcome", "UNKNOWN")
                outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1
        finally:
            cx.close()
        return _dump(
            {
                "counts_by_kind_and_state": counts,
                "match_outcomes": outcome_counts,
                "total_invoices": sum(counts.get("invoice", {}).values()),
                "total_matches": sum(outcome_counts.values()),
            }
        )

    @app.resource("ap://invoices", mime_type="application/json")
    def ap_invoices() -> str:
        """All invoices with the latest match outcome joined.

        Backbone of the AP queue: the controller scans this list, clicks an
        invoice with a non-OK outcome, lands in the diff view.
        """
        cx = dbmod.connect(settings.db_path)
        try:
            invoices = InvoiceRepo.list_all(cx, limit=200)
            items: list[dict[str, Any]] = []
            for inv in invoices:
                summary = _invoice_summary(inv)
                # Latest match for this invoice (if any)
                matches = ThreeWayMatchRepo.list_by_invoice(cx, inv.invoice_id)
                if matches:
                    latest = matches[-1]
                    summary["latest_match"] = {
                        "match_id": latest.match_id,
                        "outcome": latest.outcome.value,
                        "rationale": latest.rationale,
                        "proposed_by": latest.proposed_by,
                        "proposed_at": latest.proposed_at.isoformat(),
                    }
                else:
                    summary["latest_match"] = None
                items.append(summary)
        finally:
            cx.close()
        return _dump({"total": len(items), "items": items})

    @app.resource("ap://kpi-history", mime_type="application/json")
    def ap_kpi_history() -> str:
        """Last 6 periods of AP-native KPIs for sparkline tiles (M3.5).

        Returns ascending periods so a left-to-right sparkline reads
        chronologically. Each period carries:

        - ``invoice_count`` — invoices whose ``invoice_date`` fell in the period
        - ``pending_approvals`` — count of invoices currently in MATCHED
        - ``exceptions`` — count in DISPUTED / REJECTED
        - ``aging_0_30 / aging_30_60 / aging_60_plus`` — unpaid-invoice age buckets
        - ``dpo`` — average days payable outstanding (null if no settles that period)
        - ``exposure_usd`` — sum of unpaid invoice totals, Decimal-canonical string
        """
        from closegate_engine.workflows.ap_three_way.kpi import aggregate_history

        cx = dbmod.connect(settings.db_path)
        try:
            history = aggregate_history(cx, periods=6)
        finally:
            cx.close()
        return _dump({"periods": [p.to_dict() for p in history]})

    @app.resource("ap://invoice/{invoice_id}", mime_type="application/json")
    def ap_invoice_detail(invoice_id: str) -> str:
        """Full Invoice + PO + GRs + VendorMaster + latest ThreeWayMatch.

        Powers the Vue side-by-side diff (Invoice ↔ PO ↔ GR with
        per-line variance highlights).
        """
        cx = dbmod.connect(settings.db_path)
        try:
            inv = InvoiceRepo.get(cx, invoice_id)
            if inv is None:
                return _dump({"error": f"Invoice not found: {invoice_id}"})

            po = POrepo.get(cx, inv.po_id) if inv.po_id else None
            grs = GoodsReceiptRepo.list_by_po(cx, inv.po_id) if inv.po_id else []
            vm = VendorMasterRepo.get(cx, inv.vendor_id)
            matches = ThreeWayMatchRepo.list_by_invoice(cx, inv.invoice_id)
            latest = matches[-1] if matches else None
        finally:
            cx.close()

        return _dump(
            {
                "invoice": inv.model_dump(mode="json"),
                "purchase_order": po.model_dump(mode="json") if po else None,
                "goods_receipts": [g.model_dump(mode="json") for g in grs],
                "vendor_master": vm.model_dump(mode="json") if vm else None,
                "latest_match": latest.model_dump(mode="json") if latest else None,
                "match_history": [m.model_dump(mode="json") for m in matches],
            }
        )
