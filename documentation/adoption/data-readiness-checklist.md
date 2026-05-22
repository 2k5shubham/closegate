---
title: closegate data readiness checklist
description: A 12-item yes/no closegate data readiness checklist that scores your source data, policy, and team setup before a pilot — with a readiness band and next step.
schema_type: HowTo
---

# Data readiness checklist

<div class="answer-box" markdown>
**This is a yes/no scoring sheet** to answer one question: **is your data in shape for a closegate pilot?** Tick each of the 12 prerequisites you can answer **yes** to today — source data (5), policy and controls (4), and team setup (3). The output is a readiness band plus a concrete next step. If you find yourself fudging an answer, count it as **no** — the cost of starting with missing data is worse than fixing it first.
</div>

A yes/no scoring sheet to answer one question: **is your data in shape
for a closegate pilot?** Score yourself honestly. The output is a
readiness band + a concrete next step.

This is the page most likely to turn a "what is this" reader into a
"let me try a pilot" customer. Spend 10 minutes here before downloading
the framework.

## How to use

Tick each item you can answer **yes** to today. Count the ticks; the
band at the bottom maps your score to a recommended next step.

If you find yourself fudging an answer — count it as **no**. The cost
of starting a pilot with missing data is a worse story to your audit
team than the cost of fixing the data first.

## The 12 prerequisites

### Source data (5)

- [ ] **General ledger export available.** You can produce a JSON or
  CSV of GL entries for the last completed period within 10 minutes.
- [ ] **Subledger / bank export available** in the same shape, for
  the same period.
- [ ] **At least 3 months of historical data** is exportable (so the
  eval harness has signal beyond one period).
- [ ] **A vendor / counterparty master** exists somewhere
  authoritative (your ERP's vendor list, a Stripe customer dump,
  etc.) — closegate uses this for the vendor-bank-change check.
- [ ] **You know the source-of-truth answer** for at least 20
  randomly-selected GL ↔ SL pairs in your historical data. Without a
  ground truth set you cannot evaluate the matcher's accuracy on
  your own data.

### Schema (3)

- [ ] **Account codes are stable** between periods. If your ERP
  rotates account codes mid-period without a mapping, fix that
  before piloting.
- [ ] **Amounts are exportable as strings**, or you can normalize
  them to Decimal-canonical strings in your adapter. If your only
  export path coerces amounts to float64, you'll need to fix that —
  see [currency & rounding](../reference/currency-and-rounding.md).
- [ ] **Timestamps carry a timezone offset.** ISO 8601 with `Z` or
  `±HH:MM` works. Naive timestamps with no offset are a stop-the-line
  problem for finance correctness — see
  [timezone & calendar](../reference/timezone-and-calendar.md).

### Operational (4)

- [ ] **You can name 3 distinct human approvers** by IdP identity
  (not by spreadsheet seat). T2/T3 SoD enforcement requires distinct
  actors; you need at least three to demonstrate
  *requestor ≠ approver ≠ payer* on AP.
- [ ] **You have a `policy.yaml` skeleton.** Use one of the
  [starter policies](../policy-library/overview.md) as the baseline;
  customise the materiality threshold + sensitive accounts.
- [ ] **You have somewhere to back up `data/recon.db`** with
  long-term retention (7 years for financial-services norm). S3 with
  Object Lock, GCS with retention policy, or an internal write-once
  store all work.
- [ ] **You have at least one engineering hour per week** for the
  pilot. closegate is open-source; the framework doesn't run itself.

## Scoring

| Ticks | Band | Recommended next step |
|---|---|---|
| **12** | Ready | Run the [30/60/90 pilot plan](30-60-90-pilot-plan.md) starting Monday |
| **9–11** | Close | Fix the missing items in the next 2 weeks; then start the pilot |
| **6–8** | Not yet | Schedule a 90-day data prep block before considering a pilot; see the [change management](change-management.md) page for sequencing |
| **≤5** | Not for now | closegate isn't the right next investment. Focus on baseline accounting hygiene first; revisit in 6 months |

## What if I scored low

This page exists *because* the most expensive failure mode for an
adopter is starting a pilot on broken data and concluding "closegate
doesn't work." closegate doesn't fix data; it gates AI agents working
on top of data.

If you scored in the low bands, the right move is:

1. Pick the single biggest gap from the list (often: timestamps
   without timezone, or amounts as float64).
2. Fix it in your existing ETL / export tooling.
3. Re-score after.

Common patterns by industry:

- **SaaS startups** typically pass everything but the vendor master
  (their AP volume is too low to maintain one). The fix is to use
  Brex/Ramp/Mercury's vendor list as the authoritative source.
- **Fintech / payments** typically pass everything but historical
  data depth (they're growing fast; "3 months ago" was a different
  product). The fix is to wait the necessary months before piloting.
- **Mid-market with NetSuite/QBO** typically pass everything but the
  ground-truth set (no one ever sat down and labelled the matches).
  The fix is a 1-day data-labelling exercise on a 50-item sample.

## What the framework provides

Once your data clears the checklist, closegate handles:

- The matcher (deterministic; ships with three strategies)
- The policy gate (chokepoint for every state mutation)
- The audit log (append-only, hash-chained, tamper-evident)
- The HITL approval inbox (with batch ops, SoD enforcement, glass-box
  replay)
- The agent harness (MCP-native; works with Claude / Cursor / Mastra /
  OpenAI Apps SDK)
- Ingestion adapter scaffolds (Stripe, Plaid, Mercury, QuickBooks,
  NetSuite)
- Multi-tz close overlap detection
- Anomaly detection (duplicate references, sensitive postings,
  fat-finger)

It does **not** provide your ledger, your ETL pipeline, your IdP,
or your auditor. Those are your existing investments. closegate
sits on top of them.

## See also

- [The 30/60/90 pilot plan](30-60-90-pilot-plan.md) — what to do once
  you're ready
- [Automation comfort ladder](automation-comfort-ladder.md) — how to
  dial up auto-confirm thresholds over time
- [Pilot success criteria](pilot-success-criteria.md) — what "the
  pilot worked" looks like at end-of-90
- [Change management](change-management.md) — the most
  common starting point
