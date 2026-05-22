---
title: Moving from spreadsheets to closegate
description: The most forgiving closegate adoption path for teams closing in Excel, email, and Slack DMs today — get controls and an audit log without a six-month implementation.
---

# Adoption — moving from spreadsheets

<div class="answer-box" markdown>
**Moving from spreadsheets is the most common starting point** for closegate. You close in Excel plus email plus Slack DMs today and want closegate's controls plus audit log without forcing a six-month implementation. This is the most forgiving adoption path because you are not replacing an incumbent system — you are formalising what's already happening, with a workspace, deterministic matchers on the long tail, and one audit log replacing email and cell comments.
</div>

The most common starting point. You close in Excel + email + Slack
DMs today. You want closegate's controls + audit log without forcing
a six-month implementation onto your team.

This is the most forgiving adoption path because you're not replacing
an incumbent system — you're formalising what's already happening.

## What you have today

- A close folder in shared drive (Google Drive / SharePoint /
  Dropbox)
- One main workbook per period; tabs per account
- Match decisions in cell comments + email threads
- Approvals via "OK to close" Slack DMs
- Audit support: re-derived from email + workbook tabs + memory

## What closegate gives you in week 4

- A workspace the team logs into
- The matcher's deterministic strategies (exact / fuzzy / multi-to-one)
  surface the long tail without manual eyeballing
- Above-materiality matches refuse to confirm without distinct
  approver + recorded rationale
- One audit log replaces email + cell comments + Slack DMs
- An auditor can pull samples in minutes instead of asking for
  workbook walks

You keep the workbook for things closegate doesn't do — variance
analytics, narrative flux, the actual journal-entry posting back
into your GL. closegate slots in *next to* the workbook, not
underneath it.

## Concrete week-by-week

### Week 1 — confirm data path

- [ ] Identify the GL export format you'll feed closegate. If you
  already export GL to the workbook, that's your starting point —
  just pipe it through the [CSV adapter](../integrations/csv-and-batch.md).
- [ ] Identify the subledger / bank feed. Same drill.
- [ ] Score yourself on the
  [data readiness checklist](data-readiness-checklist.md). Honestly.
  If you're below "Ready," fix the input before continuing.

### Week 2 — install + shadow

- [ ] Install closegate + the SaaS-startup
  [starter policy](../policy-library/starter-policies/saas-startup.md).
  Customise materiality threshold + sensitive accounts.
- [ ] Run `closegate-engine seed` with the SaaS demo data first;
  walk the team through the
  [reconciliation walkthrough](../workflows/reconciliation/walkthrough.md).
- [ ] Pipe in **your** last completed period's data. Run a recon
  pass. Compare the matcher's output to what the team manually
  reconciled in the workbook. Note discrepancies — these are
  almost always input-shape issues, not framework issues.

### Week 3 — shadow run on current period

- [ ] As the current period unfolds, feed closegate the data daily.
- [ ] The team continues to do their normal workbook close.
- [ ] At close time, compare closegate's proposed matches to the
  team's workbook decisions. Where they agree, that's auto-confirm
  candidate. Where they disagree, that's where the matcher needs
  tuning OR the workbook had a quiet error.

### Week 4 — HITL run

- [ ] Switch closegate to the system of record for one tab of the
  workbook (start with the simplest account — bank reconciliation
  is typical).
- [ ] Team uses the closegate workspace for that account's matches;
  workbook still holds the rest.
- [ ] Audit log captures everything.

## Migration patterns from common workbook anti-patterns

| Workbook pattern | closegate equivalent |
|---|---|
| Cell comments documenting match decisions | Audit log `rationale` field on each match |
| "Approved by" column with initials | `actor_id` on the audit row + SoD enforcement on confirm |
| Highlighted cells for above-materiality items | `Above materiality` filter on the awaiting-review queue |
| Pivot table with state counts | KPI strip on the workspace home |
| "Reconciliation working paper" PDF for auditor | Close-summary JSON + audit-events query |
| Email thread "OK to close" | T2 confirmation with rationale; recorded in audit log |

## Pitfalls to avoid

- **Don't try to migrate the workbook's structure into `policy.yaml`.**
  The workbook reflects how your team thinks about the close;
  `policy.yaml` reflects what the system enforces. They're related
  but not the same thing.
- **Don't keep shared logins for closegate.** The audit-log value
  comes from per-user identity. If your team currently shares a
  workbook login, fix that *before* closegate adoption.
- **Don't auto-confirm too aggressively in week 4.** Start at
  [Rung 1](automation-comfort-ladder.md) (observation only) for at
  least 30 days. Climb only when the eval harness has signal you can
  trust.

## When this path doesn't work

- You're a 5-person company with no audit pressure and no AI tools
  in the picture — closegate's overhead exceeds the benefit at that
  scale. Stay in the workbook.
- Your workbook is the only place your GL exists (you don't have a
  separate accounting system) — closegate needs an external source-of-
  truth GL. Get a basic accounting system first (QuickBooks Online
  works fine).
- Your team has no engineering capacity at all — closegate is
  open-source software; it needs ~1 engineering hour per week for
  upgrades + on-call. If that's not available, a commercial vendor
  product is the right choice.

## What week 5+ looks like

- More accounts move from workbook to closegate over the next 2
  closes.
- Anomaly panel becomes the first place the controller checks each
  morning.
- The team experiments with the AI agent's chat overlay for
  exception investigation.
- The auditor's PBC request shrinks by half.

## See also

- [Data readiness checklist](data-readiness-checklist.md)
- [Change management](change-management.md)
- [30/60/90 pilot plan](30-60-90-pilot-plan.md)
- [Automation comfort ladder](automation-comfort-ladder.md)
- [Reconciliation walkthrough](../workflows/reconciliation/walkthrough.md)
