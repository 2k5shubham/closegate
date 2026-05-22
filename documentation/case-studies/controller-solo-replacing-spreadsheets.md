---
title: Case study — solo controller replacing spreadsheets
description: How a solo controller at a ~50-person Series A SaaS adopts closegate to replace spreadsheets, build an audit trail, and safely use AI in close.
---

# Case study — solo controller replacing spreadsheets

<div class="answer-box" markdown>
**The smallest-team adoption pattern.** A single controller at a
~50-person Series A SaaS ($8M ARR, QuickBooks + Stripe + Mercury) runs
the entire close out of spreadsheets, with no finance team to support
her. The board just approved an upgrade from review to full audit,
contingent on "modern controls". This narrative covers the realistic
path she took to adopting closegate on her own.
</div>

## The company

- Series A SaaS; ~50 people; $8M ARR.
- Finance team of 1: the controller. Reports to the CFO who is
  half-time on finance (also runs ops + legal).
- ERP: QuickBooks Online. Subledger: Stripe + Mercury.
- Audit: annual review (not audit) by a regional firm.
- Existing tools: Excel + Notion + Slack DMs. No AI in finance.

## The trigger

The board approved a 2024–2025 audit (upgrading from review),
contingent on the company adopting "modern controls" by the
end of the fiscal year. The controller had 6 months to figure out
what that meant.

She wanted three things:

1. A defensible audit trail without buying enterprise software.
2. Time savings — the close was eating her entire first week of
   every month.
3. A way to safely try AI assistance for the long-tail
   reconciliation work.

## Why this case is unusual

Most closegate adopters have engineering capacity. This one had
none. She paid a freelance Python developer ($2k) for the
3-day setup; her engineering ownership was limited to "running
the upgrade command quarterly."

## What they did

Adapted the [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md)
for a one-person team with no engineering bench.

### Days 1–14: setup (freelance engineer)

- Installed closegate on a small EC2 instance ($25/month).
- Wired the [Stripe](../integrations/stripe.md) +
  [Mercury](../integrations/mercury.md) +
  [QuickBooks](../integrations/quickbooks.md) adapters with
  scoped read-only tokens.
- Forked the
  [SaaS-startup starter policy](../policy-library/starter-policies/saas-startup.md).
- Set up daily backup to S3 with Object Lock + 7-year retention
  ($1/month).
- Set up the daily/weekly sweeper cron via systemd.
- Wrote a one-page runbook covering: how to access the workspace,
  what to do when something turns red, who to email when the
  engineer is needed.

### Days 15–45: shadow + HITL

- The controller worked the workspace queue alongside her usual
  spreadsheet close. Two full close cycles in shadow.
- The matcher's auto-confirm posture: Rung 1 (observation only)
  for the first cycle, then Rung 2 (exact under $1k) for the
  second.
- Anomaly panel surfaced one duplicate-billing case (vendor
  recurring charge that had silently switched from monthly to
  weekly). She added the vendor to a contractual review note;
  recovered ~$2k by canceling the duplicate.
- The CFO got a daily Slack DM from the workspace's outbox
  worker via a 30-line Python script the freelancer wrote — "no
  action needed today" or "1 above-materiality match awaiting
  your review."

### Days 46–90: AI-assisted exception triage

- Wired Claude Desktop to her closegate MCP server. Used the
  agent for exception triage — *not* for confirming matches,
  but for "find me near-miss candidates for this unmatched GL."
- The agent saved an estimated 40 minutes per close on
  exception triage alone.
- All AI activity audit-logged with the LLM session id +
  controller's actor id. The annual review auditor reviewed the
  AI usage during the December engagement and signed off
  without findings.

## Outcomes

- **Close time: 5 days → 3 days.** Recovered 2 days/month for
  the controller — used for FP&A modelling that previously got
  squeezed out.
- **One duplicate-billing case recovered** ($2k). Not life-
  changing but covered the EC2 + S3 costs for ~7 years.
- **Audit upgrade approved** by the board: closegate's audit log
  + the documented runbook satisfied the "modern controls"
  bar.
- **CFO confidence in AI tooling** went from "anxious" to
  "supportive" once she saw the audit-log trail.

## What surprised her

- **The workspace's keyboard shortcuts** (j/k/a/r) saved more time
  than any other UX feature. She processes the queue with her
  hands on the keyboard.
- **The escalation flow** was used exactly twice in 90 days, both
  to the CFO, both about above-materiality intercompany items.
  The audit trail of the escalation + resolution was useful in
  the year-end review with the auditor.
- **The anomaly panel's session-only dismissal** matched her
  mental model perfectly — she didn't want to permanently silence
  signals, just clear them from today's view.

## What didn't work

- The first attempt at scheduling the eval harness used the
  freelancer's machine; broke when he was on vacation. Moved to
  the EC2 instance. Boring lesson: don't put critical crons on
  laptops.
- The Slack DM bot was too chatty in week 2 (notified on every
  refresh). Tuned the threshold to "only when action is
  required."
- She tried to enable Rung 3 auto-confirm on month 4; rolled
  back when one auto-confirmed match later needed reversal. Stayed
  at Rung 2 for the rest of the year.

## What she'd do differently

- Skip the spreadsheet shadow run; just go straight to closegate
  as system of record on day 15. The shadow was reassuring but
  added time pressure.
- Brief the auditor in month 2, not month 8. The auditor's
  questions in December were predictable; would have been better
  to answer them earlier.
- Spend the $300/month for a part-time engineer-on-call from the
  start rather than relying on the original freelancer's
  availability.

## What's next for her

- Considering adopting AP 3-way match (her current AP volume is
  ~20 invoices/month, mostly via Bill.com).
- Considering wiring a CFP-A workflow on top of the
  closegate_policy primitive (treasury cash forecasting with
  audit trail).
- Recruiting a senior accountant to grow the team — closegate
  scales with her without becoming the bottleneck.

## See also

- [SaaS startup case study](saas-startup-50-person.md) — the
  larger-team variant of the same pattern
- [Moving from spreadsheets](../adoption/moving-from-spreadsheets.md)
- [Data readiness checklist](../adoption/data-readiness-checklist.md)
- [Daily operations](../operations/daily.md)
