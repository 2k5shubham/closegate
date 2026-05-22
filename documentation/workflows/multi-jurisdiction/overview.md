---
title: Multi-jurisdiction reconciliation workflow
description: closegate's multi-jurisdiction reference workflow exercises per-entity timezone, calendar, currency, and policy across three entities in three jurisdictions.
---

# Multi-jurisdiction reconciliation

<div class="answer-box" markdown>
**closegate's multi-jurisdiction workflow** demonstrates per-entity machinery — timezone, calendar, currency, and policy block — exercised end-to-end across three entities in three jurisdictions. The canonical demo is **Pinecrest Holdings**: a US parent, a UK sub, and a German GmbH. One general-ledger framework reconciles all three; the policy gate enforces per-entity controls; the multi-tz overlap banner surfaces the close-window gap.
</div>

The M5b reference workflow. Demonstrates closegate's per-entity
machinery — timezone, calendar, currency, policy block — exercised
end-to-end across **three entities in three jurisdictions**.

The canonical demo: **Pinecrest Holdings** — a US parent
(`us-parent`), a UK subsidiary (`uk-sub`), and a German GmbH
(`de-sub`). The same general-ledger framework reconciles all three;
the policy gate enforces per-entity controls; the multi-tz
overlap banner surfaces the close-window gap.

For an actual close walkthrough on this entity set, see
[walkthrough.md](walkthrough.md).

## What this workflow demonstrates

closegate's design rule: **every entity carries its own
`(timezone, cutoff_time, calendar, base_currency)` policy.** A
multi-jurisdiction holdco doesn't have a single UTC moment when
"April closes" — it has *N* moments, and the matcher needs to
respect that.

| Capability | Where it surfaces |
|---|---|
| Per-entity calendar | `IN_RBI` business-day arithmetic doesn't equal `JP_TSE` Golden Week handling. The matcher uses each entity's calendar for its own aged-exception sweeper. |
| Per-entity timezone | `Europe/Berlin` + 23:59 cutoff = 21:59 UTC; `America/New_York` + 23:59 cutoff = 03:59 next-day UTC. The multi-tz overlap banner makes this explicit. |
| Per-entity currency | UK in GBP, US in USD, DE in EUR. The matcher uses native currency at storage; FX conversion happens at presentation, not in the gate. |
| Per-entity policy | Each entity can override materiality threshold, sensitive accounts, SoD rules. The gate reads per-entity overrides before falling back to global. M7 made `entities[*].overrides.materiality_threshold_usd` enforced (was parsed-but-ignored). |
| Intercompany reconciliation | A transfer from `de-sub` to `us-parent` shows on both entities' books; the matcher pairs them automatically via [`AccountCodePairMatcher`](../../concepts/intercompany-matching.md) (1500-X ↔ 2500-X) — set `CLOSEGATE_IC_MATCHER=account_code_pair`. Both sides default to T2 HITL. |
| FX conversion | Cross-currency IC pairs convert via the registered [FX adapter](../../concepts/fx-rates.md). Default `fixed` (policy.yaml table); `CLOSEGATE_FX_ADAPTER=ecb_daily` opts in to ECB live rates. |
| Audit trail integrity | Every gate decision tags the entity. Per-entity audit-event filtering surfaces "what happened at de-sub on April 30." |

## The reference entity set

`seeds/holdco/entities.json`:

```json
[
  {
    "entity_id": "us-parent",
    "name": "Pinecrest Holdings, Inc. (US Parent)",
    "timezone": "America/New_York",
    "cutoff_time": "23:59",
    "calendar": "US_FEDERAL",
    "base_currency": "USD"
  },
  {
    "entity_id": "uk-sub",
    "name": "Pinecrest UK Ltd",
    "timezone": "Europe/London",
    "cutoff_time": "23:59",
    "calendar": "UK_BACS",
    "base_currency": "GBP"
  },
  {
    "entity_id": "de-sub",
    "name": "Pinecrest DE GmbH",
    "timezone": "Europe/Berlin",
    "cutoff_time": "23:59",
    "calendar": "EU_TARGET2",
    "base_currency": "EUR"
  }
]
```

The corresponding `policy.yaml` reads the entity list to build the
per-entity overlap analysis on workspace load. Adopters extend by
adding entries for `jp-sub` (Asia/Tokyo, JP_BOJ), `in-sub`
(Asia/Kolkata, IN_RBI), `au-sub` (Australia/Sydney, AU_ASX), or
`ca-sub` (America/Toronto, CA_TSX) without code changes; the M5b/M7
calendar adapters cover all of them.

### M7 — the 5-entity APAC pack

Try the full APAC shape with `make demo-holdco`:

```sh
make demo-holdco
# loads seeds/apac-holdco/ (us-parent + jp-sub + in-sub + au-sub + sg-sub)
# CLOSEGATE_IC_MATCHER=account_code_pair surfaces IC pairs first pass
```

The bundled `closegate-engine demo multi-jurisdiction` CLI runs the
full close cycle: per-entity recon, overlap-window detection,
intercompany matching, per-entity materiality routing. Output is a
structured JSON report you can pipe into the [ROI calculator](../../for-cfos/roi-calculator.md).

## The close-overlap reality

When April 30 closes across these three entities, here's what
happens in UTC (real output from
`recon://entity-overlap`):

```
DE GmbH (Europe/Berlin, CEST UTC+2)     → 21:59 Apr 30 UTC
UK Ltd  (Europe/London, BST UTC+1)      → 22:59 Apr 30 UTC
US Parent (America/New_York, EDT UTC-4) → 03:59 May 1 UTC
```

**Two overlap windows result:**

| Window | When (UTC) | Duration | Closed | Still open |
|---|---|---|---|---|
| #1 | 21:59 → 22:59 Apr 30 | 1.0h | de-sub | uk-sub, us-parent |
| #2 | 22:59 Apr 30 → 03:59 May 1 | 5.0h ⚠ straddles UTC midnight | de-sub, uk-sub | us-parent |

A vendor invoice posted at **23:30 UTC on April 30**:

- For **de-sub**: out of period (its cutoff was 21:59 UTC).
- For **uk-sub**: out of period (its cutoff was 22:59 UTC).
- For **us-parent**: still in April (its cutoff is at 03:59 May 1 UTC).

closegate's workspace banner flags this **the moment you log in**,
so the controller decides the fold-or-hold rule before the audit
team asks.

## Architecture diagram

```
         ┌─────────────────────────────────────────────┐
         │     closegate (one deployment)              │
         │                                              │
         │  policy.yaml + entities.json                 │
         │                                              │
         │  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
         │  │ us-parent│  │  uk-sub  │  │  de-sub  │   │
         │  │  USD     │  │   GBP    │  │   EUR    │   │
         │  │  US_FED  │  │  UK_BACS │  │ TARGET2  │   │
         │  └────┬─────┘  └────┬─────┘  └────┬─────┘   │
         │       │             │             │          │
         │  ┌────▼─────────────▼─────────────▼────┐    │
         │  │  shared matcher / gate / audit log  │    │
         │  └─────────────────────────────────────┘    │
         └─────────────────────────────────────────────┘
```

One audit log; per-entity event tagging; one workspace UI with
per-entity KPI breakdown.

## What you do NOT get out of the box

Honestly:

- **Statutory consolidation** (eliminating intercompany lines for
  group-level reporting). closegate surfaces the data + audit
  trail; the consolidation logic belongs in your accounting tool
  of record.
- **Multi-currency FX revaluation** for period-end translation.
  closegate stores native-currency Decimal amounts; the
  translation step is downstream.
- **Per-entity statutory reporting** (10-Q / 20-F / equivalent).
  closegate produces the data the report consumes; the report
  template is your auditor's.

If you need any of the above, the closegate audit log is your
single source of truth for the underlying transactions, and your
existing tools build on top.

## See also

- [Walkthrough](walkthrough.md) — full holdco close on real CLI
- [Multi-timezone close overlap](../../concepts/multi-tz-close-overlap.md)
  — the concept explainer
- [Multi-entity holdco starter policy](../../policy-library/starter-policies/multi-entity-holdco.md)
- [UK B2B SaaS starter policy](../../policy-library/starter-policies/uk-saas.md)
- [EU B2B SaaS starter policy](../../policy-library/starter-policies/eu-saas.md)
- [JP B2B SaaS starter policy](../../policy-library/starter-policies/jp-saas.md)
- [IN B2B SaaS starter policy](../../policy-library/starter-policies/in-saas.md)
- [Multi-entity international case study](../../case-studies/multi-entity-international.md)
- [Internationalization](../../about/internationalization.md) —
  the broader M5b context
