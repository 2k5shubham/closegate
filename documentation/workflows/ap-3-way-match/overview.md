---
title: AP 3-way match workflow overview
description: closegate's AP 3-way match reference workflow pairs invoices, POs, and goods receipts with a strict requestor-not-equal-approver-not-equal-payer SoD demo.
---

# AP 3-way match

<div class="answer-box" markdown>
**closegate's second reference workflow is AP 3-way match.** It pairs vendor invoices with the originating purchase order and the goods-receipt record, enforcing the canonical Segregation-of-Duties contract — **requestor ≠ approver ≠ payer** — through the same policy gate that protects reconciliation, with a deterministic matcher, a Vue queue, and seeded synthetic data shipping today.
</div>

closegate's **second reference workflow** — Accounts Payable invoice
matching with the canonical Segregation-of-Duties demonstration:
**requestor ≠ approver ≠ payer**.

> **Status: M3 alpha — full vertical slice shipped.** Domain models,
> deterministic matcher, FastMCP tools + resources (M3.1, M3.5),
> polymorphic `ap_records` storage, seeded synthetic data with
> adversarial cases (M3.2), CLI commands
> (`closegate-engine ap seed | status | match-all`), reference
> ingestion adapter scaffolds (M3.4), and a Vue **AP queue** with
> three-pane Invoice ↔ PO ↔ GR diff (M3.5) all ship today.

## The 3-way match contract

A vendor sends you an **invoice** asking for payment. Your team issued a
**purchase order** authorizing the spend. Your receiving function recorded
a **goods receipt** confirming what actually arrived. The 3-way match
asserts these three records are mutually consistent before payment.

```
                ┌───────────┐
                │   Invoice  │
                └─────┬─────┘
              ┌───────┼───────┐
              │       │       │
              ▼       ▼       ▼
       ┌───────────┐  │  ┌───────────────┐
       │ Purchase   │  │  │ Goods Receipt │
       │ Order (PO) │  │  └───────────────┘
       └───────────┘  │
                      ▼
              Vendor Master (bank check)
```

Specifically, the match passes when:

1. **Invoice ↔ PO**: same vendor, same PO #, line-level qty/price within tolerance
2. **Invoice ↔ GR**: invoiced quantities ≤ received quantities (no over-billing)
3. **Vendor bank match**: invoice bank details match the vendor master (no bank-change attack)

Each leg can independently fail. The matcher returns one of seven
[`MatchOutcome`](../../reference/mcp-tools.md) values; non-OK outcomes
route the invoice to T2 HITL for human resolution.

## The seven match outcomes

| Outcome | When | Routing |
|---|---|---|
| `OK` | All three legs pass | Auto + audit (T0/T1) |
| `PRICE_VARIANCE` | Line price differs from PO beyond tolerance | T2 HITL |
| `QUANTITY_VARIANCE` | Invoiced quantity exceeds received | T2 HITL |
| `PO_NOT_FOUND` | Invoice references unknown PO | T2 HITL |
| `GR_NOT_FOUND` | No goods receipt yet for this PO | T2 HITL |
| `VENDOR_MISMATCH` | Invoice vendor ≠ PO vendor | T2 HITL |
| `VENDOR_BANK_CHANGE` | Invoice bank ≠ vendor master | **T2 HITL — security-sensitive** |

`VENDOR_BANK_CHANGE` deserves special attention: it's the canonical
account-takeover signal. closegate fires it before any other check —
even a clean PO + GR doesn't override a bank mismatch. T2 HITL with
out-of-band verification is required.

## The classic SoD chain — requestor ≠ approver ≠ payer

The AP workflow demonstrates SoD across three roles:

| Role | Action | Tier |
|---|---|---|
| **Requestor** | Issues the PO; codes the invoice | T1 |
| **Approver** | Approves the invoice for payment | T2 (distinct from requestor) |
| **Payer** | Submits the payment run to the bank | T3 (distinct from requestor + approver) |

The `payment_run` FSM enforces this at the framework level:

- DRAFT → APPROVED requires `requires_distinct_actor=True` (approver ≠ requestor)
- APPROVED → SUBMITTED requires `requires_distinct_human=True` (payer ≠ approver) **and** the payer must also differ from the requestor

A lone bad actor with all three roles is structurally unable to push a
payment through. This is the audit-pleasing pattern that closegate
demonstrates as a complete vertical slice.

## Domain models

```python
from closegate_engine.workflows.ap_three_way.models import (
    Invoice, PurchaseOrder, GoodsReceipt, ThreeWayMatch,
    PaymentRun, VendorMaster, MatchOutcome,
)
```

All Pydantic 2 + Decimal end-to-end. Currency, quantities, unit prices,
totals are all `Decimal`. The currency field validates against the
`closegate_policy.currencies` registry.

The four state enums:

- `POState` (DRAFT / APPROVED / PARTIALLY_RECEIVED / FULLY_RECEIVED / CLOSED / CANCELLED)
- `InvoiceState` (RECEIVED / CODED / MATCHED / APPROVED_FOR_PAYMENT / PAID / DISPUTED / REJECTED)
- `GRState` (RECORDED / RECONCILED / DISCREPANT)
- `PaymentRunState` (DRAFT / APPROVED / SUBMITTED / SETTLED / FAILED / RECALLED)

## The deterministic matcher

```python
from decimal import Decimal
from closegate_engine.workflows.ap_three_way.matchers import (
    ThreeWayMatcher, MatcherConfig,
)

matcher = ThreeWayMatcher(MatcherConfig(
    price_tolerance_absolute=Decimal("0.05"),  # 5 cents per unit
    price_tolerance_pct=Decimal("0.005"),       # 0.5% per unit
    quantity_tolerance_absolute=Decimal("0"),   # strict by default
    allow_no_po=False,                          # require PO for every invoice
))

match = matcher.match(
    invoice=invoice,
    po=po,                              # or None (matches PO_NOT_FOUND outcome)
    goods_receipts=[gr1, gr2],          # may be empty (matches GR_NOT_FOUND)
    vendor_master=vendor_master,        # or None (skips bank-change check)
    match_id="01HXY...",
    proposed_by="llm:session-abc",
)
# match.outcome ∈ MatchOutcome; match.variances carries per-leg detail
```

Tolerance is `max(price_tolerance_absolute, po_unit_price *
price_tolerance_pct)` — both an absolute floor and a percentage ceiling.
Configure in `policy.yaml` under the `ap_three_way:` section.

## The 8 MCP tools (M3.1 — wired)

Available on the running FastMCP server (verify with
`closegate-engine mcp inspect`).

| Tool | Tier | Purpose |
|---|---|---|
| `ap_ingest_invoice` | T0 | Persist a vendor invoice payload |
| `ap_propose_invoice_coding` | T0 | LLM proposes GL-account codings per line |
| `ap_confirm_invoice_coding` | T1 | Reversibly accept the coding |
| `ap_match_three_way` | T0 | Run the deterministic matcher |
| `ap_approve_invoice_for_payment` | T2 | Distinct human approves; rationale required |
| `ap_propose_payment_run` | T2 | Group approved invoices into a payment batch |
| `ap_approve_payment_run` | T2 | Distinct approver ≠ requestor |
| `ap_submit_payment_run` | T3 | Distinct payer ≠ approver ≠ requestor |

Verify the registry knows about them:

```python
from closegate_policy.tiers import Tier, get_tool_info
import closegate_engine.workflows.ap_three_way.tools  # triggers registration

assert get_tool_info("submit_payment_run").tier is Tier.T3
```

## The agent skill

The `ap-three-way-operator` skill lives at
`packages/closegate_engine/src/closegate_engine/workflows/ap_three_way/skill.md`.
It carries the same identity / boundaries / refusal-pattern discipline as
the [recon-operator](../reconciliation/overview.md), specialized for AP:

- Cannot approve invoices for payment itself
- Cannot propose payment runs without HITL on the constituent invoices
- Cannot submit payment runs (T3 — gate refuses LLM actors structurally)
- Routes vendor-bank-change anomalies to T2 with explicit verification language

## What's shipped vs. what's pending

| Sub-milestone | Status | Delivery |
|---|---|---|
| **M3.0** | ✅ shipped | Domain models, deterministic matcher, agent skill |
| **M3.1** | ✅ shipped | FastMCP wiring; 8 AP tools live on the MCP server |
| **M3.2** | ✅ shipped | Synthetic seeds + 6 anomaly cases (one per non-OK outcome) |
| **M3.3** | ✅ shipped | `payment_run` FSM; SoD enforcement at the tool boundary |
| **M3.4** | ✅ shipped (scaffolds) | Vendor ingestion-adapter scaffolds: Stripe, Plaid, Mercury, QuickBooks, NetSuite |
| **M3.5** | ✅ shipped | Vue **AP queue** + three-pane Invoice ↔ PO ↔ GR diff with per-line variance highlights and vendor-bank-change banner. Three new MCP resources (`ap://summary`, `ap://invoices`, `ap://invoice/{id}`) + agent REST proxies (`/ap/summary`, `/ap/invoices`, `/ap/invoice/{id}`) |

## Try it now

```sh
# Load the synthetic AP seed (vendor master + POs + GRs + invoices)
closegate-engine ap seed

# Run the matcher across all unmatched invoices
closegate-engine ap match-all

# KPI dump — counts by record kind + state
closegate-engine ap status
```

For a guided narrative, see the [walkthrough](walkthrough.md).

## Where to go next

- [Walkthrough](walkthrough.md) — full CLI walkthrough using the seed pack
- [Reconciliation workflow](../reconciliation/overview.md) — the M0 reference
- [The policy gate](../../concepts/the-policy-gate.md) — what enforces the SoD chain
- [State machines](../../concepts/state-machines.md) — the FSM model AP uses
- [What we automate](../../concepts/what-we-automate.md) — the tier model
- [Architecture at a glance](../../for-engineers/architecture-at-a-glance.md) — where AP fits
