---
title: Bring-your-own adapter — wrap any finance source for closegate
description: Build a custom closegate ingestion adapter when no off-the-shelf integration exists. Wrap any Python yielder into the standard adapter lifecycle.
schema_type: HowTo
---

# Bring-your-own adapter

<div class="answer-box" markdown>
**Build a custom closegate adapter** when your finance source has no
off-the-shelf integration. Wrap any Python function that yields entries,
plug it into the standard adapter lifecycle, and the rest of closegate
(gate, FSMs, audit, eval harness) treats it identically to a shipped
adapter — same provenance, same Decimal safety, same audit trail.
</div>

## When to use this

✅ Your team has an internal API that produces finance data and you
   own the client code
✅ You need to pull from a SaaS that closegate doesn't ship an
   adapter for and won't soon
✅ You're consolidating data from several sources and want to wrap
   the consolidation behind one adapter

❌ You have a CSV file — use `csv` instead
❌ You have a relational DB — wrap the query in a yielder, or write
   the query result to a temp CSV and use `csv`

## The basic shape

```python
from datetime import UTC, date, datetime
from decimal import Decimal

from closegate_engine.ingest.bring_your_own import BringYourOwnAdapter
from closegate_engine.ingest.base import (
    IngestedEntry, Period, SourceKind,
)

# Your existing function — closegate doesn't care what it does inside.
def my_internal_yielder(period: Period):
    for txn in my_internal_client.list_transactions(period.key):
        yield IngestedEntry(
            side="GL",
            entry_id=str(txn.id),
            # Mandatory provenance fields — see overview.md
            source_adapter="byo-acme-internal",
            source_id=str(txn.id),
            source_fingerprint="acme-internal-api/v3",
            ingested_at_utc=datetime.now(UTC),
            # Accounting fields
            account_code=txn.gl_account,
            account_name=txn.gl_account_name,
            # Decimal end-to-end — coerce from string, never from float
            amount=Decimal(str(txn.amount)),
            currency=txn.currency,
            counterparty=txn.vendor,
            reference=txn.reference,
            ts=txn.posted_at,           # must be tz-aware
            entity_id="us-parent",
        )

# Wrap it.
adapter = BringYourOwnAdapter(
    name="byo-acme-internal",            # `byo-` prefix is enforced
    source_kind=SourceKind.GL,
    periods=[
        Period(
            key="2026-04",
            label="April 2026",
            start=date(2026, 4, 1),
            end=date(2026, 4, 30),
        ),
    ],
    yielder=my_internal_yielder,
    schema_fingerprint="acme-internal-api/v3",
)

# Use it like any other adapter
for period in adapter.list_periods():
    for entry in adapter.fetch_entries(period):
        persist(entry)
```

## Hard rules

### The `byo-` name prefix is enforced

The adapter raises at construction if your `name` doesn't start with
`byo-`. This is so the audit log can unambiguously distinguish
adopter-built adapters from closegate-shipped ones. Every audit row
shows `source_adapter`; an external auditor reading the log knows at
a glance which rows came from a `byo-` adapter and can ask follow-up
questions accordingly.

Good names:

- `byo-acme-internal-api`
- `byo-payroll-csv-extract`
- `byo-bank-sftp-parser`

Bad names:

- `custom` (raises)
- `internal` (raises)
- `acme` (raises — no `byo-` prefix)

### Yielder must yield `IngestedEntry`

The wrapper checks nothing about your yielder beyond what Python
type-checking gives you. If you yield strings or dicts, the engine
fails downstream with a type error — at which point you've already
half-imported a period.

The defensive pattern: type-annotate your yielder's return as
`Iterator[IngestedEntry]` and run mypy / pyright on it before
deploying.

### Decimal coercion is your responsibility

If your internal API returns amounts as floats (because it was built
in 2018 and nobody fixed it), **coerce to Decimal via str()** in your
yielder:

```python
amount=Decimal(str(txn.amount))   # safe — no IEEE-754 expansion
amount=Decimal(txn.amount)        # if txn.amount is float, raises in tests
```

The `closegate_policy.tests/conftest.py` `FloatOperation` trap will
catch silent float-Decimal coercions in CI.

### Timezones must be tz-aware

If your internal API returns naive datetimes, attach a timezone in
the yielder:

```python
from zoneinfo import ZoneInfo

posted_at = txn.posted_at.replace(tzinfo=ZoneInfo("America/New_York"))
```

Naive datetimes in `IngestedEntry.ts` will be flagged by the
production ingest job's validation step.

## Schema fingerprint

The fingerprint string you pass to `BringYourOwnAdapter` should
change whenever your upstream schema changes in a way that matters
to closegate (column added, type changed, sentinel value changed).

Conventional pattern: `<source-name>/v<n>`:

```python
BringYourOwnAdapter(
    schema_fingerprint="acme-internal-api/v3",  # bump to v4 on next schema change
    ...
)
```

This is what closegate's ingestion-job FSM compares against the
recorded fingerprint from the prior load. Schema drift fails fast.

## Where to go next

- [csv-and-batch](csv-and-batch.md) — the simpler escape hatch when your source is file-based
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — the developer hooks
- [State machines: ingestion_job](../concepts/state-machines.md) — what happens to your adapter's data downstream
