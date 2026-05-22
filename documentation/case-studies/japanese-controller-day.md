---
title: A day in the life — Japanese KK controller
description: Composite day-in-the-life narrative of a Japanese KK controller using closegate before monthly close — J-GAAP, JPY (zero-decimal), BOJ calendar.
---

# A day in the life — Japanese KK controller

<div class="answer-box" markdown>
**Composite narrative.** Tanaka-san is the *keiri buchō* (accounting
department head) at a Tokyo-based B2B SaaS *kabushiki kaisha* / KK
(~60 people, ¥800M ARR / ~$5M, J-GAAP reporting). It's two business
days before *gepputsu shimari* (monthly close) in April. This
walk-through follows her through closegate's zero-decimal JPY
formatting, BOJ calendar handling, and the daily team huddle.
</div>

## 08:30 — desk, Shinjuku

She opens the closegate workspace. The KPI strip shows amounts
in **yen with no decimal places** — JPY is a zero-decimal
currency, and closegate's per-currency precision (configured in
the [Money type](../reference/currency-and-rounding.md)) honors
this automatically:

```
GL Exposure (JPY): ¥45,678,900   (45.6 million yen)
Awaiting review: 23 · 4 above materiality (¥1M+)
```

The **Anomaly signals** panel is quiet today.

## 09:00 — *jusho-shu* meeting

Daily *jusho-shu* (information-sharing huddle) with her team of
three. The protocol: each person announces what they're working
on and any blockers. Closegate is the source of truth they
reference — the awaiting-review queue is on the team's shared
display.

In Japanese: *"Aragawa-san wa AP no batch approval, Yamamoto-san
wa fukushū-fukin no reconciliation, watashi wa torihiki-saki
master no kanri."* (Aragawa is on AP batch approval; Yamamoto is
on the deferred-revenue reconciliation; I'm on the vendor master.)

Five minutes; back to desks.

## 09:30 — vendor master maintenance

Tanaka-san's responsibility today: review three new vendor
records that came in via Money Forward (their cloud accounting
system) and need to be activated. Each vendor master record
includes bank account details that closegate's
`VENDOR_BANK_CHANGE` matcher will check against future invoices.

For one of the three vendors, the bank account detail came in via
email from a sales rep. She flags this in Slack to the procurement
team: *"Please confirm bank details via the vendor's 営業窓口
(sales contact) phone — never accept bank account via email
alone."* This is a standard control her team's been running for
two years; the audit team formalised it last year.

## 10:30 — *shōhi-zei* (consumption tax) review

Monthly review of consumption tax postings. Japan's *shōhi-zei*
runs at 10% (8% for some food). The `2204` consumption-tax control
account is `tier_override: T2` per `policy.yaml`, so every
posting required HITL.

She pulls April's audit log for `2204`:

```sh
sqlite3 data/recon.db \
  "SELECT actor_id, COUNT(*) FROM audit_events
   WHERE entry_id IN (SELECT entry_id FROM entries WHERE account_code = '2204')
   AND ts BETWEEN '2026-04-01' AND '2026-05-01'
   GROUP BY actor_id;"
```

Three distinct human actors. SoD intact. Consumption-tax exposure
for April: ¥2,340,000 — within expected range.

For the *Qualified Invoice* system (適格請求書, in effect since
October 2023), every B2B input-tax credit requires the vendor to
have a registration number. Closegate doesn't validate this
itself (downstream task) but the matcher's
[anomaly panel](../concepts/anomaly-signals.md) flags any
input-tax credit claim where the vendor master is missing the
qualified-invoice registration number — which Tanaka-san's team
added as a custom anomaly detector last quarter.

## 12:00 — lunch

She steps out to a soba shop nearby. 50 minutes.

## 13:00 — Big-4 quarterly review

Bi-quarterly call with Big-4 Japan (one of the *yondai* — the
"big four" Japanese audit firms). The auditor is reviewing March
quarter activity ahead of next month's *kessan-tōkyo*
(year-end-close meeting; Japan's fiscal year ends March 31).

The auditor: *"Tanaka-san, can you show me the March 30 above-
threshold approvals?"*

She screen-shares the workspace, Advanced tab, audit-trail
viewer. Filters: `ts >= 2026-03-30`, `ts < 2026-03-31`,
`event_type = MATCH_CONFIRMED`, threshold via the rationale
field's contents.

Eight rows. Each one carries the actor, rationale, policy clause.
She copies the JSON of three sampled rows for the auditor's
workpaper.

The auditor: *"Migoto desu."* (Beautiful.) Moves to the next ask.

## 14:00 — *zaimukaikei* (financial accounting) reconciliation

Reconciliation of the financial-accounting subledger to the
general ledger for *bukken* (fixed-asset) postings. Quarterly,
not monthly, but it lands in close week.

The matcher's two-strategy run finds 12 of 14 matches; 2 are
manual (depreciation timing differences that depend on
Japan-specific declining-balance vs. straight-line treatment).

She resolves the 2 by hand with rationale citing the *bukken
shōkyaku kisai shokan* (asset depreciation policy document) on
the company's intranet. The audit row carries the document
reference.

## 15:30 — *kessanchō* (close-week documentation) drafting

She begins drafting the close-week documentation that goes to
the Steuerung-Group (management committee). The narrative uses
material from the closegate audit log — specifically the per-
account KPIs from `closegate-engine close-summary --account
<code>`.

Claude (via the MCP server) drafts the first paragraph in
Japanese: *"4月の月次決算は順調に進捗しており、現時点で重要な
未解消差異はありません。本月の決算済み照合件数は..."* She
edits for tone and accuracy; the LLM session id is preserved on
the audit row.

## 16:30 — JP_TSE Golden Week prep

April 29 (Showa Day) and May 3-5 (Constitution Day, Greenery
Day, Children's Day) close the Tokyo Stock Exchange. The aged-
exception sweeper is configured with `calendar: JP_BOJ` so the
5-business-day clock skips these days automatically — anything
that's "aged 5 days" on April 24 won't escalate until May 6 at
the earliest. The team has documented this in the
[month-end runbook](../workflows/reconciliation/month-end-runbook.md)
template; no manual override needed.

## 17:30 — *taishitsu* (departing for the day)

She closes the laptop. Tomorrow is the last business day of
April; the cron-driven close will finalise overnight. Her week-2
calendar already has the May *kessan-tōkyo* meeting blocked.

Sayonara, week's work; tomorrow's another iteration.

## What's specific to the Japanese context

- **JPY is zero-decimal.** closegate's per-currency precision
  (`Money.format_for_locale("ja_JP")` → `¥1,234`) honors this
  automatically; never fractional yen.
- **Consumption tax + Qualified Invoice system** — sensitive
  account on every shōhi-zei line is the default.
- **Golden Week + year-end close TSE** for ~10 contiguous days
  twice a year. `JP_BOJ` (civil holidays) and `JP_TSE` (exchange
  closures) are distinct adapters; the aged-exception sweeper
  uses the entity's configured calendar.
- **Fiscal year Apr-Mar** — Japan's convention. closegate
  doesn't assume calendar-year close.
- **Big-4 Japan audit cadence** — bi-quarterly reviews + annual
  audit + interim reports (中間決算 *chūkan kessan*).
- **J-SOX vs. SOX** — Japan's analog of US SOX; the audit log +
  verbatim policy-clause refusal aligns cleanly with J-SOX
  narrative expectations.
- **Multi-language team is common.** Closegate's UI is
  English-first; team members read the audit log directly via the
  CLI when they need Japanese-language context.

## See also

- [UK SaaS controller day](uk-controller-day.md)
- [German GmbH controller day](german-gmbh-controller-day.md)
- [Indian SaaS finance lead day](indian-saas-finance-lead-day.md)
- [JP B2B SaaS starter policy](../policy-library/starter-policies/jp-saas.md)
- [Currency & rounding](../reference/currency-and-rounding.md)
