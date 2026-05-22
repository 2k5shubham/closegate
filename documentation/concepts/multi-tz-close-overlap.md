---
title: Multi-timezone close overlap windows in closegate
description: How closegate surfaces multi-entity close overlap as a first-class operator signal — when entities close at different UTC instants and the same transaction lands in or out of period.
---

# Multi-timezone close overlap

<div class="answer-box" markdown>
**When two or more entities in your group close their periods at different UTC instants**, there's an overlap window during which the same UTC transaction lands "in period" for some entities and "out of period" for others. closegate surfaces this overlap as a **first-class operator signal** — a banner at the top of the workspace — instead of hiding it in a footnote. The banner names the affected entities, the UTC window, and the entries that fall inside it.
</div>

## The problem in one sentence

> A holdco with US, UK, and German subsidiaries doesn't have a single
> UTC moment when "April closes." It has three. The hours between the
> earliest and latest are when reconciliation gets weird.

## A concrete example

Consider a parent + UK + DE structure with the standard `23:59 local`
cutoff on April 30, 2026:

| Entity | Local close | UTC instant |
|---|---|---|
| DE GmbH (`Europe/Berlin`, CEST UTC+2) | 23:59 Apr 30 | **21:59 Apr 30 UTC** |
| UK Ltd (`Europe/London`, BST UTC+1) | 23:59 Apr 30 | **22:59 Apr 30 UTC** |
| US Parent (`America/New_York`, EDT UTC-4) | 23:59 Apr 30 | **03:59 May 1 UTC** |

Two overlap windows result:

1. **21:59 → 22:59 UTC, April 30** (1 hour). Posts in this window are
   "in period" for UK and US, "out of period" for DE.
2. **22:59 Apr 30 → 03:59 May 1 UTC** (5 hours, **straddles UTC
   midnight**). Posts in this window are "in period" for US only.

A vendor invoice posted at 23:30 UTC on April 30:

- **DE**: out of period (its cutoff was at 21:59 UTC; it's now in May)
- **UK**: out of period (cutoff at 22:59 UTC)
- **US**: still in period (cutoff at 03:59 May 1 UTC)

If the consolidating ledger sits at the US parent and you fold UK + DE
into May, the same invoice is recorded twice — once as April expense
on the US books and once as May expense on the sub books — without a
matching elimination entry. **This is one of the most common
multi-jurisdictional reconciliation discrepancies** and it's almost
always discovered weeks later by an auditor.

## What closegate shows

When the workspace loads, the engine computes the overlap analysis for
the current period and surfaces it as a banner at the top of the page:

> ⚠ **Multi-timezone close window detected — period 2026-04-30**
> 3 entities · 2 overlap windows · 6.0h total gap · crosses UTC midnight
> (US Parent · UK Ltd · DE GmbH) — *Details*

Expanding the banner shows:

- Each entity's close instant in UTC, sorted earliest-first
- Each overlap window with its duration, the entities already closed,
  the entities still open, and a flag for crossing UTC midnight
- A one-sentence explainer for each window

## What you do with it

The framework does **not** decide for you whether to fold or hold.
That's a substance-of-economics judgment your controller + audit team
make against your accounting policy. closegate's job is to:

1. Show you the overlap exists, with exact UTC ranges
2. Record which entities were affected, in audit
3. Refuse to silently absorb the difference into one entity's books

When you decide (e.g. "always fold to the consolidating entity's
period"), document the rule in your `policy.yaml` and reference it on
the journal entry's `rationale` field. The next quarter's close
operator inherits the decision.

## How it works under the hood

Two layers — both shipped in M2.4:

- **Pure compute**: `closegate_policy.entity_overlap.detect_overlap_windows()`
  is a stateless function. Given a list of `EntityCloseConfig` and a
  `period_end_date`, it returns the analysis. Tested with 15 cases
  spanning DST, single-entity (no-op), tied close times, and the full
  holdco scenario.
- **Surface**: `recon://entity-overlap` MCP resource → `/entity-overlap`
  agent REST proxy → `MultiTzOverlapBanner.vue` in the workspace.
  Reads entities from `<seed_dir>/entities.json`. Single-entity
  deployments produce `has_overlap=false` cleanly — the banner stays
  hidden.

## Configuring it

Drop an `entities.json` next to your `policy.yaml`:

```json
[
  {
    "entity_id": "us-parent",
    "name": "Pinecrest Holdings, Inc. (US Parent)",
    "timezone": "America/New_York",
    "cutoff_time": "23:59"
  },
  {
    "entity_id": "uk-sub",
    "name": "Pinecrest UK Ltd",
    "timezone": "Europe/London",
    "cutoff_time": "23:59"
  },
  {
    "entity_id": "de-sub",
    "name": "Pinecrest DE GmbH",
    "timezone": "Europe/Berlin",
    "cutoff_time": "23:59"
  }
]
```

`timezone` accepts any IANA zone (`zoneinfo` is the source of truth);
`cutoff_time` is `HH:MM` in the entity's local time. The seed pack
`seeds/holdco/entities.json` is the canonical multi-entity demo.

## Caveats

- The current banner uses the **last day of the current calendar
  month** as the period end. Custom fiscal periods + per-entity period
  ends are M2 v2 work.
- The overlap surfaces a **calendar fact**, not an active warning that
  any specific transaction was misposted. To find the actual posted
  transactions inside the window, query `recon://entries` with a
  `since`/`until` filter inside the window range.
- DST transitions: the detection uses `zoneinfo`, so spring-forward /
  fall-back are handled correctly. The April vs. October close window
  for a US ↔ UK pair will differ in length by an hour because of the
  one-week gap between the US (second Sun of March) and UK (last Sun
  of March) DST starts.

## See also

- [Where data comes from](where-data-comes-from.md) — the ingestion model
- [State machines](state-machines.md) — the period_close FSM that
  enforces close-then-reopen control
- [Multi-entity holdco starter policy](../policy-library/starter-policies/multi-entity-holdco.md)
- [Multi-entity international case study](../case-studies/multi-entity-international.md)
