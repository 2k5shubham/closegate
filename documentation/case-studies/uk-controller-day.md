---
title: A day in the life — UK SaaS controller
description: Composite day-in-the-life narrative of a UK Ltd SaaS controller using closegate during close week — FRS 102, GBP base, BACS calendar, vendor-bank-change HITL.
---

# A day in the life — UK SaaS controller

<div class="answer-box" markdown>
**Composite narrative.** Sarah is a controller at a London-based UK
Ltd SaaS company (~120 people, £15M ARR, FRS 102 reporting) on the
third business day of close week. This walk-through follows her
through closegate from a District-line commute Slack notification on
a `VENDOR_BANK_CHANGE` anomaly through HITL approvals, the BACS
cutoff, and end-of-day handoff.
</div>

## 07:40 — train, coffee

Sarah checks her phone on the District line in to Embankment. One
overnight Slack notification from the closegate channel: a
`VENDOR_BANK_CHANGE` outcome on an invoice from their AWS
reseller. The chat card has the verbatim explanation + a deeplink.

She doesn't tap the deeplink — the train's about to hit a tunnel —
but she knows the work waiting for her at the office.

## 08:30 — desk

Opens the closegate workspace. The amber multi-tz banner is
hidden today (UK SaaS, single entity); the **Anomaly signals**
panel is the first thing she looks at:

> ⚠ HIGH · Vendor bank change · 1 entry · account 2100
>
> Invoice INV-2026-04-118 IBAN `DE89 3704 0044 0532 0130 00`
> differs from vendor master (`GB29 NWBK 6016 1331 9268 19`).
> Likely bank-change attack. T2 HITL required.

She opens the invoice in the AP tab. The 3-way diff shows clean
PO + GR alignment but the rose-ringed bank banner at the bottom.
She calls AWS sales on the number she has from a 2024 contract
(not the email signature on the invoice). The rep confirms there's
been **no banking change**. Account-takeover attempt.

She rejects the invoice with a rationale: *"Vendor confirmed no
bank change on phone, ref ticket #AWS-2026-04-CG-001. Forwarding
to security."*

## 09:15 — coffee + the recon queue

Mid-month bank rec on the operating account. The matcher's
overnight pass auto-confirmed 38 of 47 exact matches under the £10k
auto-confirm limit; 9 are in the awaiting-review queue.

Filter to *Above materiality*. Three items, two of them subscription
revenue (auto-rec is conservative on revenue accounts because of
the deferred-revenue waterfall — closegate respects the
`account_sensitivity` flag on `4010 Deferred Revenue Movement`).

She approves both with rationale *"deferred-revenue movement
matches Tabs invoicing report for the month, see audit chain."*
Per-match audit log captures her actor id (`human:sarah.thompson`)
+ rationale.

## 10:00 — escalation inbox

One pending escalation: an FX-spread query from the FP&A team.
They paid a Berlin contractor €4,500; the bank charged a £15
spread the FP&A team didn't recognise. The escalation reason: *"is
this in budget?"*

Sarah pulls up the underlying GL entry. The £15 is a treasury
spread, not a fee. She resolves the escalation as
`RESOLVED_CONFIRM` with the explanation, and the original
requester (a senior accountant) sees the resolution + rationale
in their workspace immediately.

## 11:00 — board pack prep

She uses Claude (via Cursor + the closegate MCP server) to draft
a one-paragraph variance commentary for the board pack. Claude's
proposal goes through `propose_match`-style audit logging under the
LLM's own actor id, so the draft is attributable to the session.

The auditor (Big-4, just transitioned this year) likes this — the
board pack now has a paper trail for the AI-generated commentary
even though the commentary itself is human-edited before being
included.

## 12:30 — lunch

She's offline 45 minutes. Slack notifications batch in the
background; the closegate channel adds two new approval cards
that landed during her lunch. The aged-exception sweeper is
configured to wait 5 BACS business days before escalating
anything — none of these are aged yet.

## 13:30 — month-end posting reconciliation

She uses the AP queue's batch action bar. Selects 12 cleanly-
matched invoices (all OK outcome, all RECEIVED state), clicks
*Approve for payment*, enters rationale *"April close — verified
via Pleo expense management cross-reference."* All 12 approved in
~3 seconds; the result modal shows 12 OK + 0 blocked.

The aged-rec aging report is now `0` for accounts in scope. Three
weeks ago that was 23. She bookmarks the screen for the day-90
pilot readout.

## 14:30 — auditor call

The Big-4 audit manager is on the call for the quarterly review.
Sarah screen-shares the workspace. The auditor asks for a
specific match the matcher confirmed last week — she clicks the
Advanced tab, audit-trail viewer, types the match id from the
auditor's spreadsheet. The audit chain renders in the expand
panel:

- `MATCH_PROPOSED` by `engine:v1` at 14:32 UTC last Wednesday
- `MATCH_CONFIRMED` by `human:david.lee` at 09:15 UTC Thursday,
  rationale *"verified against bank statement"*

The auditor: *"Lovely. Can I have the JSON of that for my
workpaper?"* She clicks **Copy JSON**. Done.

## 15:30 — incident playbook drill

Mandatory quarterly drill. She runs `closegate-engine audit
verify` from the CLI — exit 0 on the production DB. The drill
also tests restoring last month's snapshot from S3 cold storage
into a staging environment; takes 4 minutes; the restored DB also
passes `audit verify`.

She documents the drill timestamp in the team's runbook.

## 16:30 — eval review

Last week's nightly eval results: matching accuracy macro-F1
1.000 (steady); override-policy enforcement 21/21 (no regressions);
adversarial robustness 25/25; engine p95 latency 12.4 ms.

The trend graph in the Advanced tab is flat. Good. She
acknowledges in the team Slack channel.

## 17:00 — wind down

Tomorrow's day-4 close work mostly auto-runs overnight (the cron
schedule from the [daily runbook](../operations/daily.md)). She
glances at the workspace one more time:

- Awaiting review: 4 items (none above materiality)
- Exceptions: 1 (carry-forward intercompany note for the IE branch
  she'll handle Friday)
- Anomalies: 0

Closes the laptop. The tube home, the rest of the evening.

## What's different from the SaaS-startup case study

Compared to the [SaaS startup, ~50 people](saas-startup-50-person.md)
narrative:

- **More compliance scaffolding** — Big-4 auditor expects the
  full audit-evidence package; the team prepares it monthly, not
  annually.
- **More tooling co-existence** — Pleo + Tabs + Mercury UK + a
  WiseAccount feeding closegate; the [moving-from-spreadsheets
  guide](../adoption/moving-from-spreadsheets.md) describes the
  shape.
- **Compute / quantity tolerance tighter** — UK external-audit
  practice runs tighter on materiality at comparable scale (see
  the [UK starter policy](../policy-library/starter-policies/uk-saas.md)).
- **VAT control account on every diff** — UK VAT is the
  jurisdictional addition not present in the US case study.

## What's the same

- The policy gate is the same gate.
- The audit log is the same audit log.
- The reasoning replay is the same workflow.
- The keyboard shortcuts (j/k/a/r) save time the same way.

## See also

- [German GmbH controller day](german-gmbh-controller-day.md)
- [Indian SaaS finance lead day](indian-saas-finance-lead-day.md)
- [Japanese controller day](japanese-controller-day.md)
- [UK B2B SaaS starter policy](../policy-library/starter-policies/uk-saas.md)
- [SaaS startup case study](saas-startup-50-person.md)
