---
title: closegate integrations overview — IngestionAdapter contract
description: Connect closegate to your finance stack via the IngestionAdapter contract. Per-vendor adapters for NetSuite, QuickBooks, Stripe, Plaid, Mercury, and more.
schema_type: HowTo
---

# Integrations overview

<div class="answer-box" markdown>
**Connect closegate to your finance stack** via the **IngestionAdapter**
contract. This page is the developer + adopter overview; per-vendor
pages (NetSuite, QuickBooks, Stripe, etc.) ship in M3 alongside the
real-vendor adapters. Every adapter yields `IngestedEntry` records with
full provenance, Decimal-safe parsing, and a uniform interface to the
engine's gate, FSMs, and audit log.
</div>

## The contract in one diagram

```
Your source             closegate adapter            closegate engine
(NetSuite, QBO,         (IngestionAdapter            (gate, FSMs,
Stripe, Plaid,    ──►   Protocol with provenance ──► audit log,
Mercury, CSV,           fields + Decimal-safe        matchers,
your internal API)      parsing)                     workflows)
```

Every adapter implements the same Python Protocol; the engine doesn't
care whether the data arrived from an API, a CSV file, or a Python
generator function. See
[Where data comes from](../concepts/where-data-comes-from.md) for the
finance-team-facing version.

## Adapter modes

| Mode | When to use | Shipped today | Coming |
|---|---|---|---|
| **Batch file** | One-off pilots, air-gapped environments, audit re-runs | `json_seed`, `csv` | `parquet` (M3) |
| **Pull / poll** | Vendor APIs without push | — | `quickbooks`, `netsuite`, `xero`, `sage_intacct`, `stripe` (all M3) |
| **Push / webhook** | Real-time event sources | — | `webhooks` framework + `plaid`, `stripe_webhooks` (M3) |
| **BYO** | Your internal API has no off-the-shelf adapter | `bring_your_own` | — |

## Shipped today (M0)

### `json_seed` adapter

Reads the synthetic seed packs (`seeds/saas/`, `seeds/acme/`, etc.).
This is what `make demo` runs against. Provenance fields are
synthetic but the shape is identical to real-vendor adapters.

```python
from closegate_engine.ingest.json_seed import JsonSeedAdapter

adapter = JsonSeedAdapter("seeds/saas")
for period in adapter.list_periods():
    for entry in adapter.fetch_entries(period):
        # entry.amount is Decimal, entry.ts is tz-aware
        ...
```

### `csv` adapter

Generic CSV with explicit column mapping. Required for any source
where you don't have a direct API integration.

```python
from closegate_engine.ingest.csv import CsvAdapter

adapter = CsvAdapter(
    path="exports/april_gl.csv",
    side="GL",
    column_map={
        "entry_id": "JournalRef",
        "account_code": "AccountCode",
        "account_name": "AccountName",
        "amount": "Amount",
        "currency": "Currency",
        "ts": "PostingDate",
        "counterparty": "Vendor",
        "reference": "ReferenceNumber",
    },
    timezone_default="America/New_York",   # used if `ts` has no offset
)
```

Strict by design: missing required columns fail at construction, naive
timestamps without a `timezone_default` raise at parse, amount strings
that don't parse as `Decimal` raise with the row number.

### `bring_your_own` adapter

When your team has a Python function that yields entries — say, a
wrapper around an internal API — `BringYourOwnAdapter` plugs it into
the standard lifecycle:

```python
from closegate_engine.ingest.bring_your_own import BringYourOwnAdapter
from closegate_engine.ingest.base import IngestedEntry, Period, SourceKind

def my_yielder(period: Period):
    for row in my_internal_client.list(period.key):
        yield IngestedEntry(
            side="GL",
            entry_id=row["id"],
            source_adapter="byo-acme-internal",
            source_id=row["id"],
            source_fingerprint="acme-internal/v3",
            ingested_at_utc=datetime.now(UTC),
            account_code=row["acct"],
            # ...
        )

adapter = BringYourOwnAdapter(
    name="byo-acme-internal",
    source_kind=SourceKind.GL,
    periods=[Period(key="2026-04", ...)],
    yielder=my_yielder,
    schema_fingerprint="acme-internal/v3",
)
```

The `byo-` prefix on `name` is enforced so provenance is unambiguous in
the audit log.

## Coming in M3 (alongside AP 3-way match)

| Adapter | Vendor | Why this one |
|---|---|---|
| `stripe` | Stripe Reporting API | Payments + refunds + payouts; the most common AR source for SaaS |
| `plaid` | Plaid | Bank transactions via aggregator; widest US-bank coverage |
| `mercury` | Mercury Bank | Popular with US SaaS startups; direct API |
| `quickbooks` | QuickBooks Online | Most-deployed US small/mid GL |
| `netsuite` | NetSuite SuiteTalk | Mid-market default |
| `xero` | Xero | Strong outside the US |
| `sage_intacct` | Sage Intacct | Mid-market, often replaces NetSuite |
| `codat` | Codat | Unified accounting aggregator |
| `merge` | Merge.dev | Unified accounting + HRIS aggregator |

The M3 build sequence prioritizes Stripe + Plaid + QuickBooks first
(highest volume), then expands.

## Provenance fields (mandatory on every ingested entry)

| Field | Type | Purpose |
|---|---|---|
| `source_adapter` | string | Which adapter produced this row |
| `source_id` | string | The upstream's primary key (txn id, invoice no., etc.) |
| `source_fingerprint` | string (hash) | Hash of the row's schema-relevant fields — detects upstream schema drift |
| `ingested_at_utc` | datetime (UTC) | When this row entered closegate |

These four fields are how the audit trail answers "where did this row
come from?" three years later for an audit replay. PCAOB / SOX
inspectors look for exactly this metadata.

## Schema drift detection

Every adapter implements `schema_fingerprint() -> str`. The engine
compares the fingerprint at ingest-time against the recorded
fingerprint from the prior load; if they differ, the ingest job
transitions to `FAILED` rather than silently importing data with
unexpected columns.

This is the safety net for "the ERP team renamed a column and the
agent has been importing nulls for two weeks." closegate refuses to
ingest unrecognized schemas.

## Building your own adapter

If you have a finance source not in the M3 list, the workflow is:

1. Implement the `IngestionAdapter` Protocol — `list_periods()`,
   `fetch_entries()`, `health()`, `schema_fingerprint()`
2. Yield `IngestedEntry` records with the four mandatory provenance
   fields
3. Coerce amounts to `Decimal` from strings (never from floats)
4. Pin timestamps to a known timezone (or accept ISO 8601 with offset)
5. Document the column mapping + how to validate the round-trip

See the `closegate_engine.ingest.csv` source as a worked example —
it's ~200 lines and handles all the edge cases.

## Where to go next

- [Where data comes from](../concepts/where-data-comes-from.md) — the finance-team-facing version of this page
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — the full developer-hook table
- [csv adapter](csv-and-batch.md) — practical CSV setup walkthrough
- [bring_your_own adapter](bring-your-own.md) — the escape hatch in detail
