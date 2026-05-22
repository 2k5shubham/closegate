---
title: CSV and batch-file ingestion in closegate
description: Load finance data into closegate from CSV exports and batch files. The general-purpose batch loader most pilots start with for auditable ERP round-trips.
schema_type: HowTo
---

# CSV + batch-file ingestion

<div class="answer-box" markdown>
**Load CSV exports into closegate** with the general-purpose batch
adapter. Most pilots start here because every ERP can export CSV and
the round-trip is auditable in a way that API integrations sometimes
aren't. You point the adapter at a file, supply a column map, and it
yields `IngestedEntry` records with full provenance.
</div>

## The basic flow

```python
from closegate_engine.ingest.csv import CsvAdapter

adapter = CsvAdapter(
    path="exports/april_2026_gl.csv",
    side="GL",
    column_map={
        "entry_id": "JournalRef",
        "account_code": "AccountCode",
        "account_name": "AccountName",
        "amount": "Amount",
        "currency": "Currency",
        "ts": "PostingDate",
        # Optional
        "counterparty": "Vendor",
        "reference": "ReferenceNumber",
    },
    timezone_default="America/New_York",
)

for entry in adapter.fetch_entries(adapter.list_periods()[0]):
    # entry.amount is Decimal, entry.ts is tz-aware
    persist(entry)
```

## Required column mappings

| Mapping key | Purpose | Example column names |
|---|---|---|
| `entry_id` | Unique identifier in your source | JournalRef, EntryNo, TxnId |
| `account_code` | GL account code | AccountCode, Acct, GLAccount |
| `account_name` | Human-readable account name | AccountName, GLDescription |
| `amount` | Monetary amount (as string) | Amount, Debit-Credit, NetAmount |
| `currency` | ISO 4217 code | Currency, Ccy |
| `ts` | Business timestamp | PostingDate, TxnDate, EffectiveDate |

## Optional column mappings

| Mapping key | Purpose |
|---|---|
| `counterparty` | Vendor / customer / bank counterparty (for fuzzy match by name) |
| `reference` | Invoice number, batch ID, payment reference |
| `entity_id` | Legal-entity identifier (for multi-entity setups) |

## Decimal-safe amount parsing

The adapter parses each row's `amount` column via `Decimal(string)`. If
the column contains a value that can't parse as Decimal, the adapter
raises with the row number so you can fix the source:

```text
ValueError: CSV row 47: cannot parse amount column 'Amount':
[<class 'decimal.InvalidOperation'>] -- value was 'TBD'
```

Best practices for CSV exports:

- **Quote strings** to avoid comma confusion (`"$1,234.56"` vs
  `1,234.56`)
- **Strip currency symbols** in the export — the adapter does basic
  whitespace stripping but not symbol removal
- **Use raw Decimal strings** (`"1234.56"`) when you control the
  export — avoids any locale ambiguity

## Timezone handling

Three cases:

| `ts` column contains | What the adapter does |
|---|---|
| ISO 8601 with offset (`2026-04-30T15:30:00-04:00`) or `Z` (`2026-04-30T19:30:00Z`) | Parses as tz-aware datetime |
| Naive ISO 8601 (`2026-04-30T15:30:00`) **with `timezone_default` set** | Attaches the configured timezone |
| Naive ISO 8601 **without `timezone_default`** | Raises — closegate refuses to guess |

The `timezone_default` is a configuration choice you make once,
informed by your team's actual export source. Document it in your
deployment runbook.

## Schema fingerprint

Every CSV adapter produces a fingerprint based on:

- The `side` ("GL" or "SL")
- The column-mapping keys (sorted)
- A schema-version constant (`csv/v1`)

If you change the column mapping between loads, the fingerprint
changes and closegate's ingestion-job FSM rejects the new load until
a human approves the schema change. This is the safety net for "the
controller renamed their export columns and now closegate is
silently importing null counterparties."

## Pilot pattern: monthly batch + weekly audit

The common pilot rhythm:

1. **Monthly:** export GL + matching subledger as CSV at the close
   cutoff; run `closegate-engine seed --pack <your-csv-config>` to
   load both into `recon.db`
2. **Weekly during close:** review the agent's pending matches +
   exceptions through the Workspace UI
3. **Post-close:** `closegate-engine audit verify` to confirm the
   append-only triggers fired correctly; archive `recon.db` to
   immutable cold storage

Once you've done two consecutive successful month-end runs on CSV,
swap to a pull adapter (M3) to remove the manual export step.

## Where to go next

- [bring_your_own adapter](bring-your-own.md) — when CSV isn't enough
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — the developer hooks
- [Data readiness checklist](../concepts/where-data-comes-from.md#the-data-readiness-checklist) — what your source needs to look like
