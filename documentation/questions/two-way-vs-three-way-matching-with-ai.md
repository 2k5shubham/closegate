---
title: Two-way vs three-way matching with AI agents — which one?
description: Two-way matching pairs invoice ↔ PO; three-way matching adds the goods-receipt as a third leg. For AI agents, three-way is the SOX-readiness default. closegate ships three-way as its reference AP workflow.
schema_type: FAQPage
faq:
  - question: Two-way vs three-way matching with AI agents — which one?
    answer: Three-way is the SOX-readiness default. Two-way (invoice ↔ PO) catches price mismatches but misses "we paid for goods we never received." Three-way (invoice ↔ PO ↔ goods-receipt) catches both, and is the AICPA-recommended control for AP fraud prevention. closegate ships three-way as the reference workflow; two-way is a degenerate case (zero goods-receipts) and is supported when the workflow is service-based not goods-based.
---

# Two-way vs three-way matching with AI agents — which one?

<div class="answer-box" markdown>
**Three-way is the SOX-readiness default.** Two-way (invoice ↔ PO) catches
price mismatches but misses "we paid for goods we never received."
Three-way (invoice ↔ PO ↔ goods-receipt) catches both, and is the
AICPA-recommended control for AP fraud prevention. closegate ships
three-way as the reference workflow; two-way is a degenerate case (zero
goods-receipts) and is supported when the workflow is service-based not
goods-based.
</div>

## What each variant checks

| Match leg | Two-way | Three-way |
|---|---|---|
| Invoice amount = PO amount (within tolerance) | ✅ | ✅ |
| Invoice line items = PO line items | ✅ | ✅ |
| Goods received = PO line items | | ✅ |
| Goods received = invoice line items | | ✅ |

The extra third leg catches:

- **Ghost invoices** — a vendor invoices for goods never delivered
- **Partial delivery vs full invoice** — vendor ships 90 units, invoices for 100
- **Quantity-bait fraud** — vendor inflates invoice qty after legitimate PO

For service-only workflows (consulting, SaaS subscriptions, software
licensing), there *are* no physical goods, so two-way is correct. For
anything involving physical inventory, three-way is the audit-defensible
default.

## How AI agents fit in

The matcher's outcome enum makes the AI's job clear. closegate emits:

| Outcome | What the agent does |
|---|---|
| `OK` | Auto-mark `MATCHED`. T2 approver only needs to scan the dashboard. |
| `PRICE_VARIANCE` | LLM investigates — "$10 variance on a $10K invoice; supplier offered a discount" |
| `QUANTITY_VARIANCE` | LLM investigates — "invoice qty=100, GR qty=90; partial delivery?" |
| `PO_NOT_FOUND` | LLM investigates — "is this a service invoice without a PO?" |
| `GR_NOT_FOUND` | Hold for GR — engine sets a follow-up date |
| `VENDOR_MISMATCH` | T2 HITL — possible vendor-impersonation |
| `VENDOR_BANK_CHANGE` | **T2 HITL with out-of-band re-verification** — most-prosecuted AP fraud pattern |

See [AP three-way match overview](../workflows/ap-3-way-match/overview.md).

## When to allow two-way

`policy.yaml` carries a `gr_required` flag per account class:

```yaml
ap_matching:
  gr_required:
    services: false       # 2-way OK for service expenses
    inventory: true       # 3-way required for inventory
    capex: true           # 3-way required for capex
    sga_indirect: true    # 3-way required for SG&A indirect
```

The gate refuses a `MATCHED → APPROVED` transition on inventory accounts
without a GR. Auditor can read the rule directly in `policy.yaml`.

## What an auditor will ask

PCAOB AS 2110 walkthrough script:

- "How does the company detect invoices for goods never received?"
- "What evidence shows the three-way control is operating in *every* case
  on the population, not just sampled ones?"

closegate's answer to both: the `audit_events` table records the
three-way match outcome for every invoice; the auditor can sample N
invoices, look up each row, and replay the match via `reasoning_replay`.
See [audit-trail requirements](audit-trail-for-ai-reconciliation.md).

## Citations

- [AICPA — Forensic Accounting and Fraud Examination](https://www.aicpa.org/) (three-way match
  is one of the canonical anti-fraud controls)
- [SOX Section 404](https://www.sec.gov/about/laws/soa2002.pdf)
- [Association of Certified Fraud Examiners — Report to the Nations](https://acfepublic.s3.us-west-2.amazonaws.com/2024-Report-to-the-Nations.pdf)
  (AP fraud is ~12% of all internal-fraud losses)

## Related

- [AP three-way match overview](../workflows/ap-3-way-match/overview.md)
- [AP three-way match walkthrough](../workflows/ap-3-way-match/walkthrough.md)
- [MCP server for accounts-payable](mcp-server-for-accounts-payable.md)
- [Audit-trail requirements](audit-trail-for-ai-reconciliation.md)
