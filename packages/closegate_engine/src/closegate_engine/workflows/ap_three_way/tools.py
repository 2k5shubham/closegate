"""MCP tool tier registrations for the AP 3-way match workflow.

This module declares the seven AP tools' **tier + idempotency contract**
in the ``closegate_policy.tiers`` registry. The runtime FastMCP wiring
lives in :mod:`closegate_engine.workflows.ap_three_way.mcp_tools`
(registered alongside the recon tools by ``build_app()``).

Keeping the contract here separate from the MCP wiring lets adopters
host the same tools behind their own transport (e.g. an internal HTTP
service) without dragging in FastMCP — the contract is the stable
surface, the wiring is replaceable.

The 7 tools, by tier:

| Tool | Tier | Purpose |
|---|---|---|
| ``ingest_invoice`` | T0 | Read-only: parse a vendor invoice |
| ``propose_invoice_coding`` | T0 | LLM proposes GL-account codings per line |
| ``confirm_invoice_coding`` | T1 | Human accepts the coding (reversible) |
| ``match_three_way`` | T0 | Run the deterministic matcher; return outcome |
| ``approve_invoice_for_payment`` | T2 | HITL: distinct human approves |
| ``propose_payment_run`` | T2 | Group approved invoices into a payment batch |
| ``submit_payment_run`` | T3 | Dual-HITL: distinct human payer ≠ approver |

The defining SoD demonstration is the ``submit_payment_run`` chain:
**requestor ≠ approver ≠ payer**. The PR FSM enforces all three identities
are distinct; the gate refuses any submission attempt that violates this.
"""

from __future__ import annotations

from closegate_policy.tiers import Tier, register_tool


# ---------------------------------------------------------------------------
# T0 — read / propose
# ---------------------------------------------------------------------------


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(invoice_payload_sha256)",
    description="Ingest a vendor invoice (PDF / EDI / API). Parses + persists; no state mutation beyond INSERT.",
    audit_template="ap_ingest_invoice",
)
def ingest_invoice() -> None:
    """Stub — wire to FastMCP in next M3 sub-milestone.

    Real signature when wired: ``ingest_invoice(payload: bytes,
    source: str) -> Invoice``.
    """


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(invoice_id)",
    description="LLM proposes a GL-account coding per invoice line based on PO + history.",
    audit_template="ap_propose_invoice_coding",
)
def propose_invoice_coding() -> None:
    """Stub — wire to FastMCP in next M3 sub-milestone.

    Real signature: ``propose_invoice_coding(invoice_id: str) -> Invoice``
    (returns the invoice with ``InvoiceLine.gl_account_code`` populated
    on each line; CODED state).
    """


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(invoice_id, po_id)",
    description="Run the deterministic three-way matcher against an invoice; return ThreeWayMatch outcome.",
    audit_template="ap_match_three_way",
)
def match_three_way() -> None:
    """Stub — wire to FastMCP in next M3 sub-milestone.

    Real signature: ``match_three_way(invoice_id: str, po_id: str | None)
    -> ThreeWayMatch``.
    """


# ---------------------------------------------------------------------------
# T1 — reversible
# ---------------------------------------------------------------------------


@register_tool(
    tier=Tier.T1,
    idempotency_scope="(invoice_id, version)",
    description="Confirm a proposed coding (reversible — invoice can be re-coded later).",
    audit_template="ap_confirm_invoice_coding",
)
def confirm_invoice_coding() -> None:
    """Stub — T1 because the coding is reversible until the invoice is paid.

    Real signature: ``confirm_invoice_coding(invoice_id: str, version: int,
    rationale: str | None) -> Invoice``.
    """


# ---------------------------------------------------------------------------
# T2 — HITL required
# ---------------------------------------------------------------------------


@register_tool(
    tier=Tier.T2,
    idempotency_scope="(invoice_id, version)",
    description="Approve an invoice for payment (HITL; approver must differ from requestor).",
    audit_template="ap_approve_invoice_for_payment",
)
def approve_invoice_for_payment() -> None:
    """Stub — T2; the gate enforces approver ≠ invoice requestor + amount-based
    materiality routing.

    Real signature: ``approve_invoice_for_payment(invoice_id: str,
    rationale: str) -> Invoice``.
    """


@register_tool(
    tier=Tier.T2,
    idempotency_scope="(payment_run_id, version)",
    description="Group approved invoices into a payment batch (HITL — distinct from approver).",
    audit_template="ap_propose_payment_run",
)
def propose_payment_run() -> None:
    """Stub — T2; aggregator over APPROVED_FOR_PAYMENT invoices into a
    PaymentRun. Routing to T2 because the aggregator confirms the batch
    composition before payment.

    Real signature: ``propose_payment_run(invoice_ids: list[str],
    target_settlement_date: date | None) -> PaymentRun``.
    """


# ---------------------------------------------------------------------------
# T3 — dual-HITL (irreversible)
# ---------------------------------------------------------------------------


@register_tool(
    tier=Tier.T3,
    idempotency_scope="(payment_run_id, version)",
    description=(
        "Submit a payment run to the bank / ACH (T3 — dual HITL; payer must "
        "differ from both requestor and approver). Irreversible after settlement."
    ),
    audit_template="ap_submit_payment_run",
)
def submit_payment_run() -> None:
    """Stub — T3; the canonical dual-HITL action.

    The gate's tier routing for T3 is dual-distinct-human:

    - The submitter (payer) must be human
    - The submitter must differ from the run's ``approved_by`` (which
      itself differs from ``requested_by`` per the T2 approval check)

    Result: requestor ≠ approver ≠ payer. The classic SoD pattern in
    payments.

    Real signature: ``submit_payment_run(payment_run_id: str,
    rationale: str) -> PaymentRun``.
    """
