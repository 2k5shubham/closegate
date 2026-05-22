---
title: Case study — fintech payments processor (~200 people)
description: How a 200-person Series B payments processor uses closegate to reconcile customer-funds movements across Stripe, Modern Treasury, and a Big-4 audit.
---

# Case study — fintech payments processor (~200 people)

<div class="answer-box" markdown>
**A composite narrative drawn from closegate fintech adopters.** A
Series B payments processor (~200 people, $40M ARR, ~5M transactions /
month) runs customer-funds segregation across Stripe, Modern Treasury,
and a regulated subsidiary on NetSuite. Close week had stretched to 7
business days under Big-4 / SOC 2 Type 2 scrutiny. The numbers below
are illustrative; the patterns are real.
</div>

## Reproduce these numbers

As-of: **2026-05-20**. All ROI figures here come from
`closegate-engine impact-calc --seed-pack fintech --fte-count 12
--hourly-rate-usd 180 --close-days 7`. Re-run it to verify.

| Figure | Value | Source |
|---|---|---|
| Pack entries (GL + SL) | 311 | seed pack fact |
| Exceptions per close | 31 | 10% exception fraction |
| Manual hours / close | 6.2 hrs | 31 × 12 min ([FloQast 2024](https://floqast.com/the-close-process-2024)) |
| Hours saved / year | 29.76 hrs | 12 closes × 40% automatable |
| Annual $ saved | **$5,357** | 29.76 hrs × $180 senior-controller rate |
| Annual cost | $305.40 | $0.45/close × 12 + $25/month infra |
| **First-year ROI** | **1,754%** | ($5,357 − $305) / $305 × 100 |
| **Payback** | **0.7 months** | ≈ 3 weeks |
| Fraud-loss avoidance (1 prevented event / yr) | $145,000 | [ACFE 2024 RTTN](https://acfepublic.s3.us-west-2.amazonaws.com/2024-Report-to-the-Nations.pdf) |

The fraud-loss row deserves a footnote: even one prevented late-discovered
fraud event per year (median $145K per ACFE 2024) dwarfs the automation
savings. closegate's SoD + audit trail is in scope for this; the
calculator doesn't claim it, but the board case-study deck should.

> **Try it interactively.** The
> [ROI calculator](../for-cfos/roi-calculator.md) lets you slide FTE
> count, hourly rate, and close-days against the same model.

## The company

- Series B payments processor; ~200 people; $40M ARR; ~5M
  transactions/month flowing across customer-funds + own-funds
  accounts.
- Finance team of 9: 1 CFO, 1 controller, 2 senior accountants,
  3 staff, 1 FP&A, 1 finance ops.
- ERP: NetSuite. Subledger / bank: Stripe + Plaid + Modern
  Treasury + direct bank SFTP.
- Audit: Big-4. SOC 2 Type 2.
- AI tools in finance: Claude Desktop for analytics, Cursor for
  the data team's SQL.

## The problem

Close week had stretched to 7 business days. The bottleneck:
reconciling customer-funds movements across Stripe → Modern
Treasury → the operating bank → the GL, with intercompany
adjustments between the operating entity and the regulated
subsidiary that held customer funds.

The auditor flagged at the prior year-end:

1. Inconsistent rationale documentation on above-materiality
   manual journal entries.
2. No tamper-evident audit trail on the auto-match decisions —
   the existing matching tool overwrote prior states without
   leaving a chain.
3. Manual SoD enforcement only — same controller often appeared
   as proposer + approver on smaller items.

The CFO had been quietly piloting Claude for cash-flow analytics,
worried about the audit committee's response when they noticed.

## What they did

A 90-day closegate pilot focused on customer-funds reconciliation
specifically (not the entire close).

### Days 1–14

- Wired the [Stripe](../integrations/stripe.md) +
  [Plaid](../integrations/plaid.md) +
  [Mercury](../integrations/mercury.md) adapter scaffolds with
  read-only API tokens.
- Forked the
  [fintech-payments starter policy](../policy-library/starter-policies/fintech-payments.md).
  Customised: materiality $25k, sensitive accounts =
  customer-funds (1030) + customer-liabilities (2030) +
  FX-settlement (1040).
- Ran shadow on the prior month's data; compared closegate's
  matcher output to the team's manual reconciliation. 94%
  agreement, with the disagreements concentrated on
  cross-currency settlement cases (where the existing tool had
  silently used stale FX rates).

### Days 15–45

- HITL run for the customer-funds account. Three distinct human
  approvers (controller, senior accountant A, senior accountant
  B) wired with per-user actor ids.
- Anomaly panel surfaced two duplicate-reference cases the team
  had missed in the prior period (one was a vendor double-billing;
  the other a Stripe API retry that posted twice). Both resolved
  with proper journal entries + audit-logged rationale.
- Multi-tz overlap banner surfaced the regular gap between Stripe
  payouts (settled at the bank's local cutoff) and NetSuite
  postings (US Eastern). The team formalised a fold-to-current-
  period rule.

### Days 46–75

- Selective auto-confirm on Rung 2 — exact matches under $1k on
  non-sensitive accounts.
- AI agent (Claude via MCP) integrated for exception triage. The
  agent surfaced near-miss SL candidates for unmatched GLs; the
  team confirmed or rejected.
- Glass-box audit-replay used during a mid-pilot internal review;
  the head of internal audit (separate from finance) ran random
  samples and confirmed reasoning was auditable.

### Days 76–90

- Customer-funds reconciliation moved to closegate as system of
  record.
- Audit team briefed via the
  [walkthrough](../for-auditors/walkthrough-script.md) script;
  positive response.
- Day-90 readout: pilot succeeded against all four binary criteria
  (see [pilot success criteria](../adoption/pilot-success-criteria.md)).

## Outcomes (at day 90)

- **Close week reduced from 7 to 4 business days** for the customer-
  funds portion. Other close work unchanged.
- **Two duplicate-billing cases caught + recovered** ($18k +
  $42k) in the first 30 days. Self-funded the pilot.
- **Zero above-materiality matches confirmed by a single human**
  during the pilot — SoD enforced 100%.
- **Audit findings dropped from 3 to 0** at the following
  quarterly review.
- **The CFO's Claude pilot got formalised** via the closegate
  MCP server — the AI tool gained an audit trail without the
  team rebuilding their workflows.

## What they kept from before

- NetSuite as GL of record.
- Modern Treasury for actual payment movement.
- Manual journal-entry posting in NetSuite (closegate doesn't
  post JEs).
- FloQast for the non-customer-funds close tasks (the team had
  a 2-year contract).

## What surprised them

- **Anomaly panel value.** The team expected the policy gate to
  be the headline win. It was — but the unprompted duplicate-
  reference detection paid for the pilot inside 30 days.
- **Audit team enthusiasm.** They expected friction; the audit
  team's first response to the glass-box drilldown was "can we
  use this on other accounts too?"
- **Multi-tz overlap clarity.** The team had been quietly carrying
  a $50–80k unreconciled spread across the period boundary every
  month for two years; the banner surfaced it on the first close.
  Not fraud — just timing — but now it's documented.

## What they'd do differently

- Start with the materiality threshold *higher* than they did,
  then ratchet down. The first two weeks the HITL queue was
  uncomfortable.
- Wire the
  [Slack notifier](../integrations/slack.md) on day 1 (they
  added it in week 3). The escalation chain works much better
  with chat-side surfacing.
- Brief the audit committee *before* the pilot, not after the
  positive readout. Sequencing the conversation matters.

## What's next for them

- AP 3-way match workflow rollout in Q3 (currently spreadsheet-
  based).
- Treasury approval workflow built on `closegate_policy`
  standalone (no recon workflow involved).
- Contributing back: the team's intercompany-elimination check is
  becoming an [anomaly detector](../concepts/anomaly-signals.md)
  upstream.

## See also

- [Fintech-payments starter policy](../policy-library/starter-policies/fintech-payments.md)
- [Multi-entity international case study](multi-entity-international.md)
- [SaaS startup case study](saas-startup-50-person.md)
- [Data readiness checklist](../adoption/data-readiness-checklist.md)
