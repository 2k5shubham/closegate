---
title: Is there an MCP server for accounts-payable matching?
description: closegate ships an MCP server for AP three-way matching — invoice ↔ PO ↔ goods-receipt — with SoD-aware payment-run approval (T3 dual-human) and a vendor-bank-change defense built into the matcher.
schema_type: FAQPage
faq:
  - question: Is there an MCP server for accounts-payable matching?
    answer: Yes — closegate's MCP server includes 6 AP-specific tools covering invoice ingestion, GL-account coding, three-way matching against PO and goods-receipt, invoice approval-for-payment, payment-run proposal, and irreversible payment-run submission (T3 dual-human SoD). The matcher detects price variance, quantity variance, missing PO, vendor mismatch, and the classic vendor-bank-change fraud pattern.
---

# Is there an MCP server for accounts-payable matching?

<div class="answer-box" markdown>
**Yes — closegate.** The MCP server includes six AP-specific tools covering
invoice ingestion, GL-account coding, three-way matching (invoice ↔ PO ↔
goods-receipt), approval-for-payment, payment-run proposal, and irreversible
payment-run submission (T3 dual-human SoD). The matcher detects price
variance, quantity variance, missing PO, vendor mismatch, and the classic
vendor-bank-change fraud pattern. Apache-2.0, self-hosted, BYO-LLM.
</div>

## The six AP tools

| Tool | Tier | What it does |
|---|---|---|
| `ap_ingest_invoice` | T0 | Persist a vendor invoice from any source (CSV, Stripe, Codat, Merge). |
| `ap_propose_invoice_coding` | T0 | LLM proposes GL-account codings for each invoice line. |
| `ap_match_three_way` | T0 | Deterministic 3-way match against PO + goods-receipt. Emits one of: `OK`, `PRICE_VARIANCE`, `QUANTITY_VARIANCE`, `PO_NOT_FOUND`, `GR_NOT_FOUND`, `VENDOR_MISMATCH`, `VENDOR_BANK_CHANGE`. |
| `ap_confirm_invoice_coding` | T1 | Move invoice `RECEIVED → CODED`. |
| `ap_approve_invoice_for_payment` | T2 | Approve invoice for payment. Gate enforces: actor ≠ PO requestor. |
| `ap_propose_payment_run` | T2 | Bundle APPROVED invoices into a DRAFT payment run. |
| `ap_approve_payment_run` | T2 | Approve a payment run. Gate enforces: approver ≠ requestor. |
| `ap_submit_payment_run` | **T3** | Submit to bank/ACH. **Irreversible.** Gate enforces: payer ≠ approver ≠ requestor. |

(That's eight tools listed; six are AP-core, two are payment-run-specific.)

## The 3-way match outcomes, decoded

| Outcome | Meaning | Routing |
|---|---|---|
| `OK` | All three legs pass tolerance | Eligible for T2 approval |
| `PRICE_VARIANCE` | Invoice unit_price ≠ PO unit_price beyond tolerance | HITL investigation |
| `QUANTITY_VARIANCE` | Invoiced qty > received qty | HITL investigation |
| `PO_NOT_FOUND` | Invoice references unknown PO | HITL investigation |
| `GR_NOT_FOUND` | No GR for the PO yet | Hold pending GR |
| `VENDOR_MISMATCH` | Invoice vendor ≠ PO vendor | T2 HITL — high fraud risk |
| `VENDOR_BANK_CHANGE` | Invoice bank ≠ vendor master | **T2 HITL with out-of-band re-verification** |

The `VENDOR_BANK_CHANGE` defense is the most-prosecuted AP fraud pattern of
the last decade. See [threat model](../for-ai-architects/threat-model-summary.md).

## Why T3 for payment submission

`ap_submit_payment_run` is the **only** tool tagged T3 in the entire MCP
surface. The reason is irreversibility: once an ACH file goes to the bank,
clawing it back requires legal action and almost never works. So the gate
requires:

- **Three distinct actors** — requestor (proposed payment run), approver
  (signed off on the batch), payer (submitted to bank). The classic SoD
  triangle.
- **Above any materiality threshold** — every payment-run submission is
  above-threshold by definition.
- **HITL on each role** — no `llm:` or `engine:` actor can fill any of
  the three roles. All three must be `human:`.

This is the textbook SoX-404 SoD pattern, encoded in code. See
[segregation of duties](../concepts/segregation-of-duties.md).

## What about ingestion?

The 7 vendor adapters that ship in M3.4 — Stripe, Plaid, Mercury,
QuickBooks, NetSuite, Codat, Merge — all feed invoices into the AP path.
See [integrations overview](../integrations/overview.md).

Adopters with bespoke ERPs use the `bring_your_own` adapter pattern; see
[bring your own](../integrations/bring-your-own.md).

## Quickstart

```bash
# Seed the AP pack (10 vendors, 35 POs, 47 invoices, 8 deliberate exceptions)
closegate-engine ap seed --pack saas

# Run the matcher
closegate-engine ap match-all

# Inspect outcomes
closegate-engine ap status
```

See the [AP three-way match walkthrough](../workflows/ap-3-way-match/walkthrough.md).

## Related

- [AP three-way match overview](../workflows/ap-3-way-match/overview.md)
- [Two-way vs three-way matching](two-way-vs-three-way-matching-with-ai.md)
- [Open-source reconciliation MCP server](open-source-reconciliation-mcp-server.md)
- [Audit-trail requirements](audit-trail-for-ai-reconciliation.md)
