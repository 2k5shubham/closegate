---
title: AP 3-way match walkthrough with closegate
description: Hands-on closegate walkthrough that takes you from a fresh deploy to an AP 3-way match exception queue using the SaaS seed pack in roughly three minutes.
schema_type: HowTo
---

# AP 3-way match — walkthrough

<div class="answer-box" markdown>
**This walkthrough takes ~3 minutes** to go from a fresh closegate deployment to an actionable AP 3-way match exception queue. You will load the synthetic **SaaS** seed pack, run the deterministic invoice/PO/GR matcher, and inspect the Vue queue. Every command is real and every output below was captured from a live run.
</div>

A guided walkthrough of the AP workflow from a fresh closegate
deployment to an actionable exception queue, using the synthetic
**SaaS** seed pack. Every command is real; every output below is
captured from a live run.

This walkthrough takes ~3 minutes once you have closegate installed.

## Prerequisites

- closegate installed from a clone of the repository (`uv sync --all-packages`). The AP
  demo data lives in the repository's `seeds/` directory, and `pip install closegate-engine`
  does not work until the 0.1.1 PyPI release
  ([#3](https://github.com/esploro-group/closegate/issues/3)).
- `CLOSEGATE_ACTOR_ID` exported (any string starting `human:`,
  `engine:`, or `llm:`; see [SoD](../../concepts/segregation-of-duties.md))
- The repo's `seeds/saas/ap/` directory available (or your own data
  loaded through an [ingestion adapter](../../integrations/overview.md))

## 1. Load the seed pack

```sh
closegate-engine ap seed
```

```
Loaded AP pack 'saas': vendors=11 POs=38 invoices=36 GRs=34
```

You now have:

- 11 **vendor master** records (Acme Cloud, Datadog, GitHub, etc. —
  fictional analogues of real SaaS infrastructure providers)
- 38 **purchase orders** spanning the last 90 days
- 34 **goods receipts** confirming what arrived
- 36 **invoices** waiting for the matcher

> The mismatch (38 POs vs 36 invoices vs 34 GRs) is intentional —
> 6 of the invoices are deliberate **adversarial cases** built to
> exercise each non-OK outcome.

## 2. Inspect the queue

```sh
closegate-engine ap status
```

```
 AP records — counts by kind + state
┏━━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━┓
┃ Record kind    ┃ State    ┃ Count ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━┩
│ goods_receipt  │ RECORDED │    34 │
│ invoice        │ RECEIVED │    36 │
│ purchase_order │ APPROVED │    38 │
│ vendor_master  │ (none)   │    11 │
└────────────────┴──────────┴───────┘
```

Every invoice starts in `RECEIVED`. The matcher transitions ones that
match cleanly toward `MATCHED` (and ultimately `APPROVED_FOR_PAYMENT` /
`PAID`), while non-OK outcomes stay in `RECEIVED` with a
[`ThreeWayMatch`](../../reference/mcp-tools.md) record describing the
variance for your reviewer.

## 3. Run the matcher

```sh
closegate-engine ap match-all
```

```
   Three-way match results (36 invoices)
┏━━━━━━━━━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━━┓
┃ Outcome            ┃ Count ┃ % of total ┃
┡━━━━━━━━━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━━┩
│ OK                 │    30 │      83.3% │
│ PRICE_VARIANCE     │     1 │       2.8% │
│ QUANTITY_VARIANCE  │     1 │       2.8% │
│ PO_NOT_FOUND       │     1 │       2.8% │
│ GR_NOT_FOUND       │     1 │       2.8% │
│ VENDOR_MISMATCH    │     1 │       2.8% │
│ VENDOR_BANK_CHANGE │     1 │       2.8% │
└────────────────────┴───────┴────────────┘
Persisted 36 ThreeWayMatch records to ap_records.
```

30 invoices matched cleanly. **6 anomalies surfaced** — exactly one
per non-OK outcome, by design. These are your action queue.

## 4. Read the anomaly catalog

The seed pack ships with a human-readable description of each
anomaly:

```sh
cat seeds/saas/ap/anomalies.md
```

The catalog explains the financial story behind each adversarial case:

- **PRICE_VARIANCE** — vendor invoiced $14.95/unit but the PO authorized
  $12.50. Often a vendor-side pricing error or an unsanctioned mid-
  contract increase. Routes to T2 HITL with the variance amount visible.
- **QUANTITY_VARIANCE** — vendor invoiced 110 units but receiving only
  recorded 100. Could be a phantom-shipment claim or a receiving lag;
  HITL decides.
- **PO_NOT_FOUND** — invoice references `PO-2026-FAKE-001` which
  doesn't exist. Most often vendor error; sometimes the precursor to
  invoice fraud (asks you to "approve and we'll back-fill the PO").
- **GR_NOT_FOUND** — invoice arrived before the goods. Common for
  monthly subscription bills; HITL confirms the service period.
- **VENDOR_MISMATCH** — invoice claims to be from one vendor, the PO
  was issued to another. Likely a vendor swap; verify out-of-band.
- **VENDOR_BANK_CHANGE** — invoice's bank IBAN differs from the
  vendor master. **Treat as account-takeover until proven otherwise.**
  Verify out-of-band (phone, in-person, never via the email that
  carried the invoice).

## 5. Resolve via the MCP tools or the UI

For each anomaly, an LLM agent or human reviewer:

1. Reads the `ThreeWayMatch.variances` field for per-leg detail
2. (LLM) Calls `ap_propose_invoice_coding` to suggest a remediation
3. (Human) Calls `ap_approve_invoice_for_payment` with a rationale

The tool layer enforces SoD: the actor calling
`ap_approve_invoice_for_payment` cannot match the PO's
`requested_by`, and `ap_submit_payment_run` cannot match either the
requestor or the approver. See
[the MCP tools reference](../../reference/mcp-tools.md) for the full
contract.

## 6. The full payment chain (requestor ≠ approver ≠ payer)

```sh
# Alice requests (issued the PO). Already done at seed time.
# Bob approves (different actor, T2 SoD enforced):
CLOSEGATE_ACTOR_ID=human:bob \
  closegate-engine mcp serve --transport stdio &
# (LLM client calls ap_approve_invoice_for_payment via the MCP tool)

# Carol proposes the payment run (T2):
CLOSEGATE_ACTOR_ID=human:carol \
  closegate-engine mcp serve --transport stdio &
# (LLM client calls ap_propose_payment_run)

# Dave approves the run (T2, ≠ Carol):
CLOSEGATE_ACTOR_ID=human:dave \
  closegate-engine mcp serve --transport stdio &
# (LLM client calls ap_approve_payment_run)

# Eve submits to the bank (T3, ≠ Carol AND ≠ Dave):
CLOSEGATE_ACTOR_ID=human:eve \
  closegate-engine mcp serve --transport stdio &
# (LLM client calls ap_submit_payment_run)
```

If any of Bob/Carol/Dave/Eve collapses to the same actor identity at
any T2/T3 step, the gate returns a `policy_violation` envelope with
verbatim rule text — and the audit log records the attempt. The
classic [SoD](../../concepts/segregation-of-duties.md) demonstration.

## What to do next

- [Reconciliation walkthrough](../reconciliation/overview.md) — the
  M0 reference workflow
- [The approval envelope](../../concepts/the-approval-envelope.md) —
  what surfaces in your inbox / Slack / Teams when HITL is required
- [Slack notifier](../../integrations/slack.md) — wire approval
  envelopes to your team's chat
- [HITL approvals](../../concepts/hitl-approvals.md) — the operator-
  side flow for handling the inbox
