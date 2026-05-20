"""AP 3-way match workflow — second reference workflow (M3 alpha).

A purchase order, an invoice, and a goods receipt walk into a bar. The
policy gate decides whether they get a drink (= a payment).

The 3-way match contract:

- The vendor sends an **Invoice**
- The buyer issued a **PurchaseOrder** (PO) prior to the invoice
- The buyer's receiving function recorded a **GoodsReceipt** (GR) for
  what actually arrived

The match is valid when:

1. Invoice ↔ PO: same vendor, same PO number, line-level qty/price within tolerance
2. Invoice ↔ GR: invoiced quantities ≤ received quantities (no over-billing)
3. Vendor bank details on the invoice match the vendor master (no
   bank-change attack)

Each leg is a separate gate decision; the **`payment_run` FSM** ties
them together and gates submission as T3 dual-HITL (preparer ≠ approver
≠ payer — the canonical SoD demonstration).

> **Status: alpha.** Domain models, matchers, MCP tool stubs, skill text,
> and tests ship here. Seeded AP data + the FastMCP tool decorations +
> the Vue UI for the AP queue land in subsequent M3 sub-milestones.

Public surface:

- `closegate_engine.workflows.ap_three_way.models` — Invoice, PurchaseOrder,
  GoodsReceipt, ThreeWayMatch (Pydantic, Decimal end-to-end)
- `closegate_engine.workflows.ap_three_way.matchers.ThreeWayMatcher` — the
  matcher class
- `closegate_engine.workflows.ap_three_way.tools` — MCP tool stubs with
  tier registration
"""

from closegate_engine.workflows.ap_three_way import matchers, models, tools

__all__ = ["matchers", "models", "tools"]
