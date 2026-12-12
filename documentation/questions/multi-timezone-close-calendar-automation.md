---
title: How does multi-timezone close-calendar automation work?
description: Multi-timezone close requires per-entity timezone, cutoff time, and business-day calendar. closegate's calendar module supports 11 calendars and surfaces overlap windows as a first-class signal so transactions don't land in the wrong period.
schema_type: FAQPage
faq:
  - question: How does multi-timezone close-calendar automation work?
    answer: Each legal entity gets its own (timezone, cutoff_time, calendar) policy. The engine converts every transaction timestamp into the right entity's local time before binning it into a close period. When two entities' cutoffs differ in absolute UTC, the dashboard surfaces the overlap window as a red banner — controllers see exactly which transactions straddle the gap and can decide. closegate ships 11 calendars (US Federal, NYSE, SIFMA, EU TARGET2, UK BACS, JP TSE/BoJ, IN NSE/BSE/RBI) plus civil-holiday fallbacks per country.
---

# How does multi-timezone close-calendar automation work?

<div class="answer-box" markdown>
**Each legal entity gets its own `(timezone, cutoff_time, calendar)`
policy.** The engine converts every transaction timestamp into the right
entity's local time before binning it into a close period. When two
entities' cutoffs differ in absolute UTC, the dashboard surfaces the
**overlap window** as a red banner — controllers see exactly which
transactions straddle the gap. closegate ships **11 calendars** (US
Federal, NYSE, SIFMA, EU TARGET2, UK BACS, JP TSE/BoJ, IN NSE/BSE/RBI)
plus civil-holiday fallbacks per ISO 3166-1 country code.
</div>

## Why per-entity (not per-company)

A US-parent + EU-subsidiary holdco has three different "month-end"s:

- US parent: 23:59 ET on the last calendar day, US Federal business day
- EU sub: 23:59 CET on the last calendar day, TARGET2 business day
- Japanese sub: 23:59 JST on the last calendar day, JP TSE business day

A single transaction at 23:30 ET on April 30 lands in:

- US parent's April (it's still April 30 locally)
- EU sub's May (it's already May 1 in Berlin)
- Japanese sub's May (it's been May for hours in Tokyo)

If you bin by a single "company" cutoff, two-thirds of the entities see
the wrong period. closegate's per-entity policy fixes this.

## The 11 built-in calendars

| Calendar | Purpose | Library |
|---|---|---|
| `US_FEDERAL` | Federal Reserve / ACH business days | `holidays` |
| `US_NYSE` | NYSE trading days (T+1 since 2024) | `pandas_market_calendars` |
| `US_SIFMA` | SIFMA fixed-income recommendations | `pandas_market_calendars` |
| `EU_TARGET2` | ECB TARGET2 — Sat/Sun + Jan 1 + Good Friday + Easter Monday + May 1 + Dec 25/26 | custom |
| `UK_BACS` | UK BACS bank business days | `holidays` (GB) |
| `JP_BOJ` | Bank of Japan / JP civil closures | `holidays` (JP) |
| `JP_TSE` | Tokyo Stock Exchange (XTKS) | `pandas_market_calendars` |
| `IN_NSE` | National Stock Exchange of India | `pandas_market_calendars` |
| `IN_BSE` | Bombay Stock Exchange | `pandas_market_calendars` |
| `IN_RBI` | Reserve Bank of India bank days | `holidays` (IN) |
| `CIVIL_<CC>` | Civil holidays per ISO 3166-1 alpha-2 | `holidays` |

Adopters register custom calendars via `register_calendar(name, adapter)`.
See [calendars reference](../reference/timezone-and-calendar.md).

## The first-class overlap signal

```python
from closegate_policy.calendar import (
    EntityCalendarPolicy, Calendar, detect_close_overlap,
)
from datetime import date

us_parent = EntityCalendarPolicy("us-parent", "America/New_York", "23:59",
                                   Calendar.US_FEDERAL)
uk_sub = EntityCalendarPolicy("uk-sub", "Europe/London", "23:59",
                                Calendar.UK_BACS)
de_sub = EntityCalendarPolicy("de-sub", "Europe/Berlin", "23:59",
                                Calendar.EU_TARGET2)

overlaps = detect_close_overlap(
    [us_parent, uk_sub, de_sub],
    period_end=date(2026, 4, 30),
)
# Returns 3 pairwise overlap windows — the dashboard renders these as
# red banners so the controller knows where the gap-window transactions
# land.
```

The Vue workspace's `MultiTzOverlapBanner` component surfaces these. See
[multi-tz close overlap](../concepts/multi-tz-close-overlap.md) for the
controller-facing pattern.

## Business-day arithmetic

```python
from closegate_policy.calendar import (
    next_business_day, previous_business_day, business_days_between,
)

next_business_day(date(2026, 12, 24), Calendar.UK_BACS)
# → 2026-12-29 (skips Christmas + Boxing Day + weekend)

business_days_between(date(2026, 5, 13), date(2026, 5, 20), Calendar.EU_TARGET2)
# → 5
```

Used by the [aged-exception sweeper](../concepts/exceptions-and-recovery.md)
— exceptions sitting more than 5 business days are escalated, where "5"
is measured on the entity's calendar.

## What changes when you add an entity

1. Add an entry to `entities.json`:
   ```json
   {
     "entity_id": "uk-sub",
     "timezone": "Europe/London",
     "cutoff_time": "23:59",
     "calendar": "UK_BACS"
   }
   ```
2. (Optional) Add a localized policy override per entity in `policy.yaml`.
3. Re-run the recon pass; the engine partitions transactions per entity
   automatically.

The holdco seed pack (`seeds/holdco/`) ships a worked example with
three entities (US parent, UK sub, DE sub).

## Related

- [Multi-tz close overlap concept](../concepts/multi-tz-close-overlap.md)
- [Multi-jurisdiction workflow](../workflows/multi-jurisdiction/overview.md)
- [Calendars reference](../reference/timezone-and-calendar.md)
- [`closegate_policy.calendar`](https://github.com/esploro-group/closegate/blob/main/packages/closegate_policy/src/closegate_policy/calendar.py)
