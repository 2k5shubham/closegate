"""SQLite repositories for the AP 3-way match workflow.

A single polymorphic `ap_records` table holds every record kind
(vendor_master, purchase_order, invoice, goods_receipt, three_way_match,
payment_run). The full payload is stored as JSON; denormalized columns
(`vendor_id`, `po_id`, `invoice_id`, `state`, `entity_id`) carry the
fast-lookup keys.

Trade-off: less type-safe than per-kind tables; far less migration overhead
while the workflow is alpha. Per-type tables + materialized views ship in
M3.5 alongside the Vue UI's denormalized read paths.

Decimal-safety: payloads are written + read via `json.loads(...,
parse_float=Decimal)` so amounts never touch Python `float`.
"""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from typing import Any

from closegate_engine.workflows.ap_three_way.models import (
    GoodsReceipt,
    Invoice,
    InvoiceState,
    PaymentRun,
    PaymentRunState,
    POState,
    PurchaseOrder,
    ThreeWayMatch,
    VendorMaster,
)

# ---------------------------------------------------------------------------
# JSON helpers — Decimal-safe round-trip
# ---------------------------------------------------------------------------


def _json_default(obj: Any) -> Any:
    """Decimal → string for JSON serialization."""
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _dump(payload: dict) -> str:
    return json.dumps(payload, default=_json_default)


def _load(blob: str) -> dict:
    return json.loads(blob, parse_float=Decimal)


def _model_dump(record: Any) -> dict:
    """Pydantic model → dict using model_dump(mode='json'); preserves Decimal as string."""
    return record.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Vendor master
# ---------------------------------------------------------------------------


class VendorMasterRepo:
    """CRUD for the vendor master record kind."""

    @staticmethod
    def upsert(cx: sqlite3.Connection, vm: VendorMaster) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, vendor_id) "
            "VALUES (?, 'vendor_master', ?, ?) "
            "ON CONFLICT(record_id) DO UPDATE SET "
            "  payload = excluded.payload, "
            "  updated_at_utc = datetime('now')",
            (vm.vendor_id, _dump(_model_dump(vm)), vm.vendor_id),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, vendor_id: str) -> VendorMaster | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'vendor_master'",
            (vendor_id,),
        ).fetchone()
        if row is None:
            return None
        return VendorMaster.model_validate(_load(row["payload"]))

    @staticmethod
    def list_all(cx: sqlite3.Connection) -> list[VendorMaster]:
        rows = cx.execute(
            "SELECT payload FROM ap_records WHERE record_kind = 'vendor_master' ORDER BY record_id"
        ).fetchall()
        return [VendorMaster.model_validate(_load(r["payload"])) for r in rows]


# ---------------------------------------------------------------------------
# Purchase orders
# ---------------------------------------------------------------------------


class POrepo:
    """CRUD for purchase_order records (avoiding the name `PORepo` to keep readable)."""

    @staticmethod
    def upsert(cx: sqlite3.Connection, po: PurchaseOrder) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, state, "
            "vendor_id, po_id, entity_id) "
            "VALUES (?, 'purchase_order', ?, ?, ?, ?, ?) "
            "ON CONFLICT(record_id) DO UPDATE SET "
            "  payload = excluded.payload, state = excluded.state, "
            "  updated_at_utc = datetime('now')",
            (
                po.po_id,
                _dump(_model_dump(po)),
                po.state.value,
                po.vendor_id,
                po.po_id,
                po.entity_id,
            ),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, po_id: str) -> PurchaseOrder | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'purchase_order'",
            (po_id,),
        ).fetchone()
        if row is None:
            return None
        return PurchaseOrder.model_validate(_load(row["payload"]))

    @staticmethod
    def list_by_vendor(cx: sqlite3.Connection, vendor_id: str) -> list[PurchaseOrder]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'purchase_order' AND vendor_id = ? "
            "ORDER BY created_at_utc",
            (vendor_id,),
        ).fetchall()
        return [PurchaseOrder.model_validate(_load(r["payload"])) for r in rows]

    @staticmethod
    def list_by_state(cx: sqlite3.Connection, state: POState) -> list[PurchaseOrder]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'purchase_order' AND state = ? "
            "ORDER BY created_at_utc",
            (state.value,),
        ).fetchall()
        return [PurchaseOrder.model_validate(_load(r["payload"])) for r in rows]

    @staticmethod
    def count(cx: sqlite3.Connection) -> int:
        return cx.execute(
            "SELECT COUNT(*) FROM ap_records WHERE record_kind = 'purchase_order'"
        ).fetchone()[0]


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------


class InvoiceRepo:
    @staticmethod
    def upsert(cx: sqlite3.Connection, inv: Invoice) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, state, "
            "vendor_id, po_id, invoice_id, entity_id) "
            "VALUES (?, 'invoice', ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(record_id) DO UPDATE SET "
            "  payload = excluded.payload, state = excluded.state, "
            "  updated_at_utc = datetime('now')",
            (
                inv.invoice_id,
                _dump(_model_dump(inv)),
                inv.state.value,
                inv.vendor_id,
                inv.po_id,
                inv.invoice_id,
                inv.entity_id,
            ),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, invoice_id: str) -> Invoice | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'invoice'",
            (invoice_id,),
        ).fetchone()
        if row is None:
            return None
        return Invoice.model_validate(_load(row["payload"]))

    @staticmethod
    def list_by_state(cx: sqlite3.Connection, state: InvoiceState) -> list[Invoice]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'invoice' AND state = ? "
            "ORDER BY created_at_utc",
            (state.value,),
        ).fetchall()
        return [Invoice.model_validate(_load(r["payload"])) for r in rows]

    @staticmethod
    def list_by_po(cx: sqlite3.Connection, po_id: str) -> list[Invoice]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'invoice' AND po_id = ? "
            "ORDER BY created_at_utc",
            (po_id,),
        ).fetchall()
        return [Invoice.model_validate(_load(r["payload"])) for r in rows]

    @staticmethod
    def list_all(cx: sqlite3.Connection, *, limit: int | None = None) -> list[Invoice]:
        sql = "SELECT payload FROM ap_records WHERE record_kind = 'invoice' ORDER BY created_at_utc"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        rows = cx.execute(sql).fetchall()
        return [Invoice.model_validate(_load(r["payload"])) for r in rows]


# ---------------------------------------------------------------------------
# Goods receipts
# ---------------------------------------------------------------------------


class GoodsReceiptRepo:
    @staticmethod
    def upsert(cx: sqlite3.Connection, gr: GoodsReceipt) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, state, po_id) "
            "VALUES (?, 'goods_receipt', ?, ?, ?) "
            "ON CONFLICT(record_id) DO UPDATE SET "
            "  payload = excluded.payload, state = excluded.state, "
            "  updated_at_utc = datetime('now')",
            (gr.gr_id, _dump(_model_dump(gr)), gr.state.value, gr.po_id),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, gr_id: str) -> GoodsReceipt | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'goods_receipt'",
            (gr_id,),
        ).fetchone()
        if row is None:
            return None
        return GoodsReceipt.model_validate(_load(row["payload"]))

    @staticmethod
    def list_by_po(cx: sqlite3.Connection, po_id: str) -> list[GoodsReceipt]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'goods_receipt' AND po_id = ? "
            "ORDER BY created_at_utc",
            (po_id,),
        ).fetchall()
        return [GoodsReceipt.model_validate(_load(r["payload"])) for r in rows]


# ---------------------------------------------------------------------------
# Three-way matches
# ---------------------------------------------------------------------------


class ThreeWayMatchRepo:
    @staticmethod
    def insert(cx: sqlite3.Connection, m: ThreeWayMatch) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, "
            "po_id, invoice_id) "
            "VALUES (?, 'three_way_match', ?, ?, ?)",
            (
                m.match_id,
                _dump(_model_dump(m)),
                m.po_id or None,
                m.invoice_id,
            ),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, match_id: str) -> ThreeWayMatch | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'three_way_match'",
            (match_id,),
        ).fetchone()
        if row is None:
            return None
        return ThreeWayMatch.model_validate(_load(row["payload"]))

    @staticmethod
    def list_by_invoice(cx: sqlite3.Connection, invoice_id: str) -> list[ThreeWayMatch]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'three_way_match' AND invoice_id = ? "
            "ORDER BY created_at_utc",
            (invoice_id,),
        ).fetchall()
        return [ThreeWayMatch.model_validate(_load(r["payload"])) for r in rows]


# ---------------------------------------------------------------------------
# Payment runs
# ---------------------------------------------------------------------------


class PaymentRunRepo:
    @staticmethod
    def upsert(cx: sqlite3.Connection, pr: PaymentRun) -> None:
        cx.execute(
            "INSERT INTO ap_records(record_id, record_kind, payload, state, entity_id) "
            "VALUES (?, 'payment_run', ?, ?, ?) "
            "ON CONFLICT(record_id) DO UPDATE SET "
            "  payload = excluded.payload, state = excluded.state, "
            "  updated_at_utc = datetime('now')",
            (
                pr.payment_run_id,
                _dump(_model_dump(pr)),
                pr.state.value,
                pr.entity_id,
            ),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, payment_run_id: str) -> PaymentRun | None:
        row = cx.execute(
            "SELECT payload FROM ap_records WHERE record_id = ? AND record_kind = 'payment_run'",
            (payment_run_id,),
        ).fetchone()
        if row is None:
            return None
        return PaymentRun.model_validate(_load(row["payload"]))

    @staticmethod
    def list_by_state(cx: sqlite3.Connection, state: PaymentRunState) -> list[PaymentRun]:
        rows = cx.execute(
            "SELECT payload FROM ap_records "
            "WHERE record_kind = 'payment_run' AND state = ? "
            "ORDER BY created_at_utc",
            (state.value,),
        ).fetchall()
        return [PaymentRun.model_validate(_load(r["payload"])) for r in rows]


# ---------------------------------------------------------------------------
# Cross-cutting: AP KPIs
# ---------------------------------------------------------------------------


def ap_state_counts(cx: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """Return ``{record_kind: {state: count}}`` for the AP dashboard."""
    rows = cx.execute(
        "SELECT record_kind, COALESCE(state, '(none)') AS state, COUNT(*) AS c "
        "FROM ap_records GROUP BY record_kind, state"
    ).fetchall()
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        out.setdefault(r["record_kind"], {})[r["state"]] = r["c"]
    return out
