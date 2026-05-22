---
title: A day in the life — Indian SaaS finance lead
description: Composite day-in-the-life narrative of an Indian SaaS finance lead using closegate during GSTR-3B filing week — Ind-AS, INR base, RBI calendar.
---

# A day in the life — Indian SaaS finance lead

<div class="answer-box" markdown>
**Composite narrative.** Priya is the head of finance at a Bangalore-
based B2B SaaS Pvt Ltd (~150 people, ₹70 crore ARR / ~$8M, Ind-AS
reporting, recently raised Series B). It's GSTR-3B filing week — the
most-watched week of every month for Indian finance teams. This
walk-through follows her through closegate from morning chai through
GST reconciliation, HITL approvals, and end-of-day handoff.
</div>

## 08:00 — morning chai

Priya checks her phone over chai before the office. The closegate
Slack channel has one overnight notification: a duplicate-
reference anomaly on the AWS Mumbai region bill. She makes a
mental note.

## 09:00 — desk, Whitefield

Opens the closegate workspace. Amounts in the KPI strip render
with **Indian-numeric grouping** because the team's locale
preference is `en_IN`:

```
GL Exposure (INR): ₹2,34,56,789.45  (2.34 crore)
Awaiting review: 47 · 12 above materiality
```

The 2-crore-plus exposure on a single account would have looked
"₹234,567,890" with Western grouping — the team kept saying
"that's 23.4 crore, not 2.34 crore" on every monthly review,
which is why she switched the locale months ago.

## 09:15 — anomaly: AWS duplicate reference

She opens the anomaly. AWS Mumbai posted invoice
`INV-2026-04-MUM-0042` on April 14 and again on April 28. Same
ref, same amount. Pulls up the AWS console — both invoices are
real (different EC2 fleets). The reference duplication is a
billing-portal quirk; not fraud.

She dismisses the anomaly for the session with a note for the
team Slack channel: *"AWS billing reuses ref no. for split-fleet
invoices; verified on console."*

## 10:00 — GST reconciliation (the heavy lift)

April GSTR-3B is due May 20. Today's work: reconcile output GST
across three control accounts:

- `2210` — Output CGST (central)
- `2211` — Output SGST (state — Karnataka, since they're in
  Bangalore)
- `2212` — Output IGST (integrated — for inter-state sales)

Each control account is `tier_override: T2` in `policy.yaml`. So
every posting requires Priya or her senior accountant to
approve. The system enforces this; her predecessor used to do all
three roles herself, which the auditor flagged last year.

She pulls the April audit log per GST account:

```sh
sqlite3 data/recon.db \
  "SELECT actor_id, event_type, COUNT(*) FROM audit_events
   WHERE entry_id IN (SELECT entry_id FROM entries
                       WHERE account_code IN ('2210','2211','2212'))
   AND ts BETWEEN '2026-04-01' AND '2026-05-01'
   GROUP BY actor_id, event_type;"
```

Three distinct human actors confirmed; SoD intact.

She exports the per-customer GST breakdown to a CSV for the
GST portal upload. The audit row that originally approved each
journal entry carries the customer's GSTIN (15-character GST
identification number) — captured in the rationale by team
convention.

## 11:30 — daily standup

Five-minute standup with her team of 4. They walk:

- Aged exceptions: 2 carry-forward items from March (foreign
  receivable, both with documented rationale)
- Today's blockers: none — the workspace's KPI strip is the
  status board

Standup wraps in 4 minutes. Everyone's already worked the queue
overnight (the team is geographically split: 2 in Bangalore, 1 in
Hyderabad, 1 in Mumbai; closegate's per-user-actor model means
they don't step on each other).

## 12:30 — lunch

Cantina lunch. 45 minutes. The closegate aged-exception sweeper
won't fire on anything that hasn't crossed 5 RBI business days;
nothing today.

## 13:30 — Pleo Series B audit prep

The company recently raised a Series B. The investor's audit team
wants to see April + March audit-trail samples. Priya uses the
[sample PBC list](../for-auditors/sample-pbc-list.md) as the
shopping list:

- 20 random matches in March → glass-box drilldown samples
- All `VENDOR_BANK_CHANGE` events for Q1 → confirmed: 1 attempted,
  caught + reported to security
- Full audit log for April → exported via CLI
- `closegate-engine audit verify` output → exit 0; saved
- Eval-harness results for last 90 days → exported

Each artefact is **5-10 minutes of CLI**; the alternative (the
team's pre-closegate workflow) was 2 days of spreadsheet
wrangling per period.

The audit team's first response: *"Can we get this for every
investor diligence going forward?"* The CFO bookmarks for the
board pack.

## 15:00 — TDS reconciliation

TDS = Tax Deducted at Source. Indian-specific: many vendor
payments (consultants, rent, professional services) trigger
withholding obligations. closegate doesn't compute TDS
(downstream Tally / Zoho task) but the audit log carries which
account-code postings *should* have triggered TDS withholding.

She runs a query: payments to professional-service vendors above
the TDS threshold (₹30,000/yr per vendor) that don't have a
corresponding `2400 TDS Payable` posting. Returns 3 items —
two are legitimate exemptions (services under threshold-bound
sub-categories); one is a missed deduction.

The missed deduction is a problem. She opens the matched payment,
escalates to the senior accountant for back-dated TDS posting +
late-payment interest calculation, with rationale *"April 12
payment to legal counsel ₹45,000; TDS at 10% under §194J should
have been deducted; late deposit + interest before May 7 deadline."*

The escalation routes via the M2.6 inbox; the Slack notifier
posts the card to the team channel; the senior accountant
acknowledges in 10 minutes.

## 16:00 — board pack drafting

She uses Claude (via Cursor + MCP) to draft the finance section
of the monthly board pack. The agent has read-only access to
`recon://status`, `recon://entries`, and the audit log via MCP.
It composes a 3-paragraph variance commentary; she edits for
voice + accuracy.

The audit row for Claude's session is preserved — model version
`claude-sonnet-4-6-20251022`, session id, the prompt template hash,
the tool calls it made. When the audit committee asks (and they
do, every quarter) *"who wrote this commentary"*, the answer is
*"Priya, with Claude proposing structure; here's the session
audit trail."*

## 17:30 — wind down

The day's queue: cleared. Tomorrow's day-3 close work includes
the inter-company management-fee reconciliation with the
Delaware C-Corp parent (different timezone, different policy
clause, same closegate framework via the
[multi-jurisdiction walkthrough](../workflows/multi-jurisdiction/walkthrough.md)
shape).

She closes the laptop. The drive home is 35 minutes in Bangalore
traffic.

## What's specific to the Indian context

- **GST is the recurring heavyweight.** Monthly GSTR-3B filing,
  separate central/state/integrated tracking. The
  [IN starter policy](../policy-library/starter-policies/in-saas.md)
  tier-overrides every GST control account by default.
- **TDS is a parallel obligation.** closegate surfaces missed
  TDS deductions via the anomaly panel + escalation chain.
- **Indian-numeric grouping matters for review speed.** The
  team reads in lakh / crore; the workspace renders the same way
  via the `en_IN` locale.
- **Multi-city team is common.** Closegate's per-user actor +
  SoD enforcement means a Hyderabad-based accountant can confirm
  a Bangalore-based controller's proposal without coordination
  beyond the workspace.
- **Investor diligence is frequent.** Series B / pre-IPO funding
  cycles trigger audit-trail pulls every 3-6 months; closegate
  makes each pull a CLI command instead of a sprint.
- **Statutory + tax + regulatory complexity.** Companies Act
  2013 + Income Tax Act + GST Acts + ICAI auditing standards +
  SEBI (for listed) + RBI (for forex) all overlap. closegate
  doesn't navigate this for you; it makes the audit-trail piece
  defensible.

## See also

- [UK SaaS controller day](uk-controller-day.md)
- [German GmbH controller day](german-gmbh-controller-day.md)
- [Japanese controller day](japanese-controller-day.md)
- [IN B2B SaaS starter policy](../policy-library/starter-policies/in-saas.md)
- [Anomaly signals](../concepts/anomaly-signals.md)
