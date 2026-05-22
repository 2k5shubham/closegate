---
title: Case study — multi-entity international holdco
description: How a US-parent with UK and Germany subsidiaries ($40M consolidated revenue, 15-person finance) piloted closegate to handle multi-tz cutoffs and intercompany.
---

# Case study: multi-entity international holdco

<div class="answer-box" markdown>
**A fictional but realistic walkthrough.** Pinecrest Holdings (made
up) is a US-parent with subsidiaries in the UK (Xero / GBP) and
Germany (DATEV / EUR) at $40M consolidated revenue and a 15-person
finance team. Multi-entity consolidation took two weeks, with
intercompany reconciliation across three timezones as the biggest
sink. They piloted closegate in Q4 2025; this case study walks
through what changed.
</div>

> **Disclaimer.** Every detail below is illustrative. No real company is
> represented; all numbers and names are synthetic.

## Reproduce these numbers

As-of: **2026-05-20**. ROI figures come from the new
`apac-holdco` seed pack (5 entities, USD/JPY/INR/AUD/SGD) which extends
the original US+UK+DE pilot pack with two APAC subs:
`closegate-engine impact-calc --seed-pack apac-holdco --fte-count 18
--hourly-rate-usd 160 --close-days 8`.

| Figure | Value | Source |
|---|---|---|
| Pack entries (GL + SL) | 432 | seed pack fact (5 entities) |
| Currencies in play | 5 (USD, JPY, INR, AUD, SGD) | seed pack `currencies` |
| Exceptions per close | 43 | 10% exception fraction |
| Manual hours / close | 8.6 hrs | 43 × 12 min ([FloQast 2024](https://floqast.com/the-close-process-2024)) |
| Hours automatable / close | 3.44 hrs | 40% × manual ([Numeric 2024](https://www.numeric.io/)) |
| Hours saved / year | 41.28 hrs | 12 closes × 3.44 |
| Annual $ saved | **$6,605** | 41.28 hrs × $160 group-controller rate |
| Annual cost | $305.40 | $0.45/close × 12 + $25/month infra |
| **First-year ROI** | **2,163%** | ($6,605 − $305) / $305 × 100 |
| **Payback** | **0.6 months** | ≈ 18 days |
| Intercompany pairs surfaced | per `closegate-engine demo multi-jurisdiction` | [`AccountCodePairMatcher`](../concepts/intercompany-matching.md) |
| Multi-tz overlap windows / close | 1–3 | [`entity_overlap` module](../concepts/multi-tz-close-overlap.md) |

The headline savings ($6.6K/yr) understate the value for multi-entity
adopters — the binding constraint isn't accountant-hours, it's group
controller's weekend time chasing intercompany. The case study below
quantifies that separately.

> **Try it interactively.** The
> [ROI calculator](../for-cfos/roi-calculator.md) lets you slide FTE
> count, hourly rate, close-days, and seed pack against the same model.
> Pick "APAC holdco" to reproduce these figures live.

## The starting point

**Structure:**
- Pinecrest US (parent, NetSuite, USD)
- Pinecrest UK (subsidiary, Xero, GBP)
- Pinecrest DE (subsidiary, DATEV, EUR)

**Team:** 15 — group controller, 3 entity controllers (US/UK/DE), 6
senior accountants, 5 staff accountants
**Pain:** Multi-entity consolidation took 2 weeks of close-month, with
intercompany reconciliation as the single biggest time sink. The group
controller habitually worked through the second weekend to chase
intercompany differences across 3 timezones.

**Specific bottleneck — multi-tz cutoffs:** A transaction posted at
02:00 UTC on the 1st in the US parent (= 22:00 ET on the 30th, prior
period in NY) was the *current* period in DE (where 02:00 UTC = 03:00
CET, current month). Group controller had a private Excel macro to
catch these; nobody else understood it.

**Trigger:** The group controller was approaching retirement. The CFO
wanted to institutionalize the multi-tz close knowledge before it
walked out the door.

## The decision

After evaluating BlackLine ($120k/year ACV but no multi-tz model),
Numeric ($60k/year ACV with intercompany support but US-only), and
building internal (~6 engineer-months), the CFO chose closegate.

Reasoning in the budget memo:

> "The multi-tz close-overlap detection is exactly what our group
> controller has been doing manually for 8 years. closegate's
> per-entity calendar policy + the explicit overlap-detection feature
> codify the institutional knowledge in a way the next group controller
> can read. Our existing process documentation calls this 'experience
> pattern' — closegate calls it `detect_close_overlap()`."

## The 30-day shadow run

**Week 1–2:** Engineering forked the
[multi-entity holdco starter policy](../policy-library/starter-policies/multi-entity-holdco.md)
to a `policy.yaml`:

```yaml
entities:
  - entity_id: us-parent
    name: "Pinecrest Holdings, Inc."
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"
  - entity_id: uk-sub
    name: "Pinecrest UK Ltd"
    timezone: "Europe/London"
    cutoff_time: "23:59"
    calendar: "UK_BACS"
    base_currency: "GBP"
  - entity_id: de-sub
    name: "Pinecrest DE GmbH"
    timezone: "Europe/Berlin"
    cutoff_time: "23:59"
    calendar: "EU_TARGET2"
    base_currency: "EUR"
```

The group controller reviewed each entity's `(timezone, cutoff_time,
calendar)` and signed off.

**Week 3:** First multi-tz overlap detection run on the November 2025
period:

```
Multi-tz close overlaps for 2025-11-30:
  us-parent cutoff 2025-12-01 04:59 UTC vs uk-sub cutoff 2025-11-30 23:59 UTC
  us-parent cutoff 2025-12-01 04:59 UTC vs de-sub cutoff 2025-11-30 22:59 UTC
  uk-sub cutoff 2025-11-30 23:59 UTC vs de-sub cutoff 2025-11-30 22:59 UTC
```

The dashboard surfaced 11 transactions in the gap windows. The group
controller's review:

- 8 of 11 were correctly handled by the existing manual process
- 2 were edge cases the manual process had been getting wrong for
  years (low-materiality, unnoticed)
- 1 was a genuine novelty — a German payroll posting that should have
  hit the UK sub, caught for the first time

**Agreement rate: 95% on the manual edge cases; +3 net new findings
the manual process missed.** The group controller was sold.

## The 60-day parallel run

**Intercompany matching:** Tagged every account starting with `US-1500`,
`UK-1500`, `DE-1500` as `tier_override: T2`. Any match touching an
intercompany account routed to HITL — no auto-confirm regardless of
amount.

**Per-entity materiality:** Set differently per entity (UK and DE
calibrated to local-currency reporting; consolidated to USD for the
parent). Required `policy.yaml` extensions that closegate's spec parser
handled cleanly.

**FX handling:** The pilot used a fixed daily FX rate per the
`fx_rates:` section in `policy.yaml`. The group controller pushed a
daily-FX-feed adapter into the engineering backlog (M3 work).

**Result of November parallel run:**

| Metric | Manual process | closegate |
|---|---|---|
| Wall-clock time | 14 days | 11 days |
| Group controller hours | 38 | 22 |
| Intercompany unmatched at month-end | 8 | 0 |
| Multi-tz transactions correctly binned | 8 of 11 | 11 of 11 |
| Net new findings | 0 | 3 |

The 3-day reduction was significant — the close calendar slipped from
"second weekend in" to "first weekend out" for the first time in years.

## The 90-day audit walkthrough

**Three audit teams:** US (Big 4), UK (Big 6), DE (mid-tier German firm).
Each got the
[auditor one-pager](../for-auditors/one-pager.md) +
[control mapping](../for-auditors/control-mapping-detailed.md).

**The DE auditor pushed back hardest** — their training tradition is
strict on tamper-evidence; they wanted hash-chained audit, not just
SQLite triggers. The group controller explained the M5 hash-chained
roadmap + interim mitigation (immutable cold-storage backups + SHA-
256 comparison). The DE auditor accepted with a follow-up check
scheduled for the next year.

**The UK and US auditors approved without conditions** — they liked
the verbatim rule text + the per-entity calendar declaration showing
in audit rows.

**Day 90 decision: GO LIVE for US + UK + DE intercompany. Defer
single-entity reconciliation rollout to year 2.**

## Year 2

The single-entity rollout was straightforward — same architecture, three
new policy files, three weeks of parallel run per entity. By Q4 2026,
all three entities + intercompany were running on closegate.

**Group controller retirement:** The new group controller (internal
promotion from US controller) onboarded in 6 weeks. The
[multi-entity holdco starter policy](../policy-library/starter-policies/multi-entity-holdco.md)
+ the audit log were the institutional knowledge transfer. The Excel
macro from the old controller was decommissioned.

**Cost:**
- Year 1: $42k (implementation + Anthropic + hosting + minor compliance)
- Year 2 (steady state): $35k/year
- Comparable BlackLine multi-entity offering: $180k/year ACV

**Net:** ~$140k/year saved + a successor-ready process.

## What surprised them

- The multi-tz overlap detection was the demo's most-discussed feature
  with auditors. None of the auditors had seen it explicitly modeled
  before; one US partner asked for a copy of `policy.yaml` for his own
  reference.
- The DE sub's auditor became the most enthusiastic adopter
  internally — he found two multi-tz misclassifications in the first
  quarter that had been undetected for at least 2 years.
- The intercompany-matching FSM caught a structural issue:
  US→UK intercompany was being booked as receivable on the US side and
  payable on the UK side with a 1-day lag; the gate's
  `requires_distinct_actor` rule on `intercompany.match` (a custom T2
  workflow they added in year 2) required two entity controllers to
  agree on the period assignment before the match confirmed.

## What didn't go to plan

- The fixed FX rate caused minor friction during the December 2025
  close (USD/EUR moved 2% in the month). The daily-feed adapter
  shipped in February 2026.
- The DE entity's DATEV export needed a custom CSV adapter with
  unusual column mappings; the data-engineering team spent 3 days
  building it.
- The group controller initially resisted the dashboard's red-banner
  multi-tz overlap warnings — "I always knew about these, why is the
  system shouting at me?". Resolved by adding a per-entity-pair
  acknowledgment ("dismiss for this period") that's audit-logged.

## Lessons for adopters in similar shape

1. **Tag intercompany accounts forced-human from day one.** Don't try
   to auto-confirm; the regulatory exposure isn't worth the time saved.
2. **Per-entity materiality is the right model.** Don't try to
   normalize to one global threshold; entities operate at different
   scales.
3. **Multi-tz overlap detection deserves its own dashboard widget.**
   If you have a multi-entity holdco, this is the single most valuable
   feature closegate ships.
4. **Brief each audit team separately.** A US auditor's questions
   differ from a German auditor's; don't run a joint walkthrough.
5. **The institutional-knowledge transfer was unexpected upside.**
   Every team has a "the senior controller knows these patterns by
   heart" risk; codifying them in `policy.yaml` is succession planning.

## Where to go next

- [Multi-entity holdco starter policy](../policy-library/starter-policies/multi-entity-holdco.md)
- [Timezone and calendar reference](../reference/timezone-and-calendar.md)
- [SaaS startup case study](saas-startup-50-person.md) — the
  smaller-shape adoption story
- [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md)
