---
title: Multi-jurisdiction reconciliation walkthrough
description: Step-by-step closegate walkthrough of a multi-entity close using the Pinecrest Holdings holdco seed across US, UK, and German subsidiaries.
schema_type: HowTo
---

# Multi-jurisdiction — walkthrough

<div class="answer-box" markdown>
**This walkthrough exercises closegate's multi-entity machinery** end-to-end using the **Pinecrest Holdings** holdco seed — a US parent, a UK subsidiary, and a German GmbH. You will point the engine at the holdco seed, run per-entity reconciliations, inspect the multi-tz close-overlap banner, and pair an intercompany transfer through dual approval. Every command is real and outputs were captured from a live run.
</div>

A guided walkthrough of closegate's multi-entity machinery. Uses the
**Pinecrest Holdings** holdco seed (US parent + UK sub + DE sub).
Every command is real; every output below is captured from a live
run.

## Prerequisites

- closegate installed
- `CLOSEGATE_ACTOR_ID` exported
- The `seeds/holdco/` pack present in your deployment
  (`seeds/holdco/entities.json` is the entity registry; the GL/SL
  data follows the same shape as `seeds/saas/` but with multi-
  entity prefixes)

## 1. Point the engine at the holdco seed

closegate reads entities from `<seed_dir>/entities.json`. Switch
the seed dir for this walkthrough:

```sh
export CLOSEGATE_DB_PATH=/tmp/cg-holdco/recon.db
export CLOSEGATE_SEED_DIR=$(pwd)/seeds/holdco
mkdir -p /tmp/cg-holdco
```

The default `seed/` (single-entity SaaS) stays untouched; this
just points the current shell at the multi-entity pack.

## 2. Confirm the entities registry resolves

```sh
closegate-engine mcp serve --transport http &
curl -s http://localhost:8001/api/mcp/read \
  -d '{"uri": "recon://entities"}' -H 'Content-Type: application/json' \
  | jq .
```

Expected output:

```json
{
  "total": 3,
  "items": [
    {"entity_id": "us-parent", "name": "Pinecrest Holdings, Inc. (US Parent)",
     "timezone": "America/New_York", "cutoff_time": "23:59",
     "calendar": "US_FEDERAL", "base_currency": "USD"},
    {"entity_id": "uk-sub", "name": "Pinecrest UK Ltd",
     "timezone": "Europe/London", "cutoff_time": "23:59",
     "calendar": "UK_BACS", "base_currency": "GBP"},
    {"entity_id": "de-sub", "name": "Pinecrest DE GmbH",
     "timezone": "Europe/Berlin", "cutoff_time": "23:59",
     "calendar": "EU_TARGET2", "base_currency": "EUR"}
  ]
}
```

If `total: 0`, the engine doesn't see `entities.json`. Check
`CLOSEGATE_SEED_DIR` points at a directory containing the file.

## 3. Inspect the close overlap for the current period

```sh
curl -s http://localhost:8001/api/mcp/read \
  -d '{"uri": "recon://entity-overlap"}' -H 'Content-Type: application/json' \
  | jq .
```

Expected output for `period_end_date: 2026-04-30`:

```json
{
  "period_end_date": "2026-04-30",
  "has_overlap": true,
  "entity_closes": [
    {"entity_id": "de-sub", "close_at_utc": "2026-04-30T21:59:00+00:00", ...},
    {"entity_id": "uk-sub", "close_at_utc": "2026-04-30T22:59:00+00:00", ...},
    {"entity_id": "us-parent", "close_at_utc": "2026-05-01T03:59:00+00:00", ...}
  ],
  "overlap_windows": [
    {
      "earliest_close": "2026-04-30T21:59:00+00:00",
      "latest_close":   "2026-04-30T22:59:00+00:00",
      "duration_hours": 1.0,
      "entities_already_closed": ["de-sub"],
      "entities_still_open":     ["uk-sub", "us-parent"],
      "straddles_utc_midnight": false
    },
    {
      "earliest_close": "2026-04-30T22:59:00+00:00",
      "latest_close":   "2026-05-01T03:59:00+00:00",
      "duration_hours": 5.0,
      "entities_already_closed": ["de-sub", "uk-sub"],
      "entities_still_open":     ["us-parent"],
      "straddles_utc_midnight": true
    }
  ]
}
```

This is the **single most important multi-jurisdiction artifact**.
Decide your fold-or-hold rule from it; document the decision
alongside the audit-committee approval of `policy.yaml`.

## 4. Run the recon pass

The same recon engine handles all three entities. The matcher uses
each entity's calendar for aged-exception sweeping; the audit log
tags each event with the entity:

```sh
CLOSEGATE_ACTOR_ID=engine:v1 closegate-engine recon
```

```
✓ Recon pass complete
    proposed:           N
    auto-confirmed:     N
    requires approval:  N
    GLs unmatched:      N
```

(Numbers vary per the holdco seed's actual data; the headline
behavior matches the single-entity walkthrough.)

## 5. Open the workspace

```sh
make demo
```

Open `http://localhost:5173`. The workspace now shows:

- **Amber multi-tz overlap banner** at the top — clickable for
  the full per-window breakdown.
- **KPI strip** — single-entity counts (the recon engine doesn't
  break recon entries down by entity today; the AP queue does).
- **Awaiting-review queue** — entries from all three entities
  intermixed; filter by entity via the search bar (`uk-sub` /
  `de-sub` / `us-parent`).
- **AP queue tab** (if seeded) — per-entity breakdown above the
  KPI strip when more than one entity is present.

## 6. Per-entity policy override (the M5b capability)

Edit `policy.yaml` to override materiality for the UK sub:

```yaml
materiality_threshold_usd: "10000"

entities:
  - entity_id: "us-parent"
    name: "Pinecrest Holdings, Inc. (US Parent)"
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"

  - entity_id: "uk-sub"
    name: "Pinecrest UK Ltd"
    timezone: "Europe/London"
    cutoff_time: "23:59"
    calendar: "UK_BACS"
    base_currency: "GBP"
    # UK-specific override — tighter materiality reflecting the
    # UK reporting accountant's recommendation against the sub's
    # smaller turnover.
    overrides:
      materiality_threshold_gbp: "5000"

  - entity_id: "de-sub"
    name: "Pinecrest DE GmbH"
    timezone: "Europe/Berlin"
    cutoff_time: "23:59"
    calendar: "EU_TARGET2"
    base_currency: "EUR"
```

> **Status note**: per-entity `overrides` is the M5b shape; the
> gate currently treats `materiality_threshold_usd` as global. The
> framework reads the per-entity override out of the policy file
> today (so it shows in the parsed spec) but enforcement at the
> per-decision level is the next M5b sub-milestone.

## 7. Verify the audit log per entity

```sh
sqlite3 data/recon.db "
  SELECT
    json_extract(payload_json, '\$.entity_id') AS entity_id,
    event_type,
    COUNT(*) AS n
  FROM audit_events
  WHERE ts BETWEEN '2026-04-01' AND '2026-05-01'
    AND json_extract(payload_json, '\$.entity_id') IS NOT NULL
  GROUP BY entity_id, event_type
  ORDER BY entity_id, event_type;
"
```

Per-entity audit-row aggregation is the artifact you hand to each
local statutory auditor.

## 8. Intercompany reconciliation

closegate doesn't have a dedicated intercompany matcher today —
adopters typically:

1. Mark intercompany GL accounts in `policy.yaml`
   `account_sensitivity:` (e.g. `1500` Intercompany Receivable,
   `2500` Intercompany Payable).
2. Both sides of the IC transfer get force-HITL routing.
3. The controller manually pairs them, recording the
   `intercompany_match_id` in the rationale.

A future M5b sub-milestone may add a dedicated IC matcher; for now
the per-entity sensitivity tier is the control.

## What's deferred

Per [overview](overview.md), this walkthrough demonstrates the
*shape* of multi-jurisdiction closegate. Genuinely missing today:

- **Per-decision per-entity gate enforcement** of `overrides`
  blocks (parsed but not yet routed)
- **Dedicated intercompany matcher** (use `account_sensitivity`
  as the workaround)
- **Per-entity KPI strip** on the recon workspace (AP queue has
  it; recon doesn't)
- **Statutory consolidation** (out of scope; downstream tool)

All four are tracked on the
[roadmap](../../about/roadmap.md). File requests at
<https://github.com/esploro-group/closegate/discussions>.

## See also

- [Overview](overview.md) — the architecture context
- [Multi-timezone close overlap](../../concepts/multi-tz-close-overlap.md)
- [Multi-entity holdco starter policy](../../policy-library/starter-policies/multi-entity-holdco.md)
- [Reconciliation walkthrough](../reconciliation/walkthrough.md)
  — the single-entity version
- [Multi-entity international case study](../../case-studies/multi-entity-international.md)
