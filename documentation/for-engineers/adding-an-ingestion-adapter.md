---
title: Adding an ingestion adapter to closegate
description: Hour-long walkthrough for writing a closegate ingestion adapter — the single Python Protocol that makes CSV files, Stripe APIs, and webhooks look identical to the engine.
---

# Adding an ingestion adapter

<div class="answer-box" markdown>
**closegate's ingestion is built around a single Python Protocol**, so a CSV file, a Stripe API call, and a webhook receiver all look identical to the engine. You implement `IngestionAdapter` — `list_periods`, `fetch_entries`, `health`, and `schema_fingerprint` — and the engine handles the rest. This page is the hour-long walkthrough of what would otherwise be a multi-day "where do I even start" task.
</div>

## The contract — one Python Protocol

```python
from closegate_engine.ingest.base import (
    AdapterHealth,
    IngestedEntry,
    IngestionAdapter,
    Period,
    SourceKind,
)

class MyAdapter:
    name: str = "my_source"
    source_kind: SourceKind = SourceKind.GL  # or SUBLEDGER, BANK, INVOICE, ...

    def list_periods(self) -> list[Period]: ...
    def fetch_entries(self, period: Period, *, since: datetime | None = None) -> Iterator[IngestedEntry]: ...
    def health(self) -> AdapterHealth: ...
    def schema_fingerprint(self) -> str: ...
```

`IngestionAdapter` is a `runtime_checkable` Protocol, so:

```python
assert isinstance(MyAdapter(), IngestionAdapter)
```

…is the test that pins your contract.

## What every entry must carry

`IngestedEntry` has four **provenance** fields that are not optional:

- `source_adapter: str` — your adapter's `name`
- `source_id: str` — the upstream's primary key
- `source_fingerprint: str` — a hash of the upstream record's
  schema-relevant fields (your `schema_fingerprint()` value is the
  sensible default)
- `ingested_at_utc: datetime` — the UTC instant your adapter pulled it

Why mandatory: every gate decision the engine makes references the
audit log; every audit row references back to where the data came
from. If a transaction was ingested at v1 of an adapter schema and
gates fired at v2, an auditor can answer "would the same decision fire
today?" — but only if provenance is intact.

## Step-by-step: a fictional payroll-vendor adapter

Suppose you use **Wagely** for payroll and want closegate to ingest
each pay run as a SUBLEDGER source.

### 1. Sketch the class

```python
# myapp/ingest/wagely.py
import hashlib
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal

from closegate_policy.clock import gate_now_utc
from closegate_engine.ingest.base import (
    AdapterHealth, IngestedEntry, Period, SourceKind,
)


_SCHEMA_VERSION = "wagely/v1-2026-04"


class WagelyAdapter:
    name = "wagely"
    source_kind = SourceKind.PAYROLL

    def __init__(self, *, api_key_env: str = "WAGELY_API_KEY",
                 ledger_account_code: str = "5100"):
        self.api_key_env = api_key_env
        self.ledger_account_code = ledger_account_code
```

### 2. List periods

Wagely runs payroll twice a month. List the most recent N pay runs:

```python
    def list_periods(self) -> list[Period]:
        # Fetch the last 26 pay runs (~ 1 year of bi-monthly).
        runs = self._list_pay_runs(limit=26)  # adopter helper
        return [
            Period(
                key=r["id"],
                label=f"Pay run {r['period_label']}",
                start=r["period_start"],
                end=r["period_end"],
            )
            for r in runs
        ]
```

### 3. Yield entries

```python
    def fetch_entries(
        self, period: Period, *, since: datetime | None = None,
    ) -> Iterator[IngestedEntry]:
        ingested = gate_now_utc()
        fingerprint = self.schema_fingerprint()
        for line in self._fetch_pay_run_lines(period.key):
            if since and line["posted_at"] <= since:
                continue
            yield IngestedEntry(
                side="SL",
                entry_id=line["id"],
                source_adapter=self.name,
                source_id=line["id"],
                source_fingerprint=fingerprint,
                ingested_at_utc=ingested,
                account_code=self.ledger_account_code,
                account_name="Payroll Expense",
                amount=Decimal(str(line["amount"])),
                currency=line["currency"],
                counterparty=line["employee_name"],
                reference=f"WAGELY-{period.key}-{line['id']}",
                ts=line["posted_at"],
                raw=line,  # keep the wire payload for auditors
            )
```

> **Decimal discipline.** `Decimal(str(amount))` — never
> `Decimal(amount)`. The lint rule + `FloatOperation` test trap
> will fail your CI if you slip.

### 4. Implement `health` and `schema_fingerprint`

```python
    def health(self) -> AdapterHealth:
        import os
        if not os.environ.get(self.api_key_env):
            return AdapterHealth(
                name=self.name, healthy=False,
                reason=f"{self.api_key_env} not set",
            )
        # Optionally ping the upstream `/v1/health` endpoint here.
        return AdapterHealth(
            name=self.name, healthy=True,
            last_success_utc=gate_now_utc(),
        )

    def schema_fingerprint(self) -> str:
        return hashlib.sha256(
            f"{_SCHEMA_VERSION}:{self.ledger_account_code}".encode()
        ).hexdigest()[:16]
```

### 5. Write the conformance test

```python
# tests/test_wagely_adapter.py
from closegate_engine.ingest.base import IngestionAdapter
from myapp.ingest.wagely import WagelyAdapter

def test_wagely_satisfies_protocol():
    assert isinstance(WagelyAdapter(), IngestionAdapter)
```

Done. The engine will accept your adapter alongside the built-ins
without any framework changes.

## Reference adapters as templates

The five vendor scaffolds in
`closegate_engine.ingest.vendors` are deliberately written as
**starting points** — copy one of them and edit the body of
`fetch_entries`. The ones we ship:

| Vendor | Source kind | Pattern |
|---|---|---|
| `stripe` | SUBLEDGER | Stripe Reporting API + idempotent SDK pagination |
| `plaid` | BANK | `transactions_sync` cursor + webhook augmentation |
| `mercury` | BANK | Bearer-token offset pagination |
| `quickbooks` | GL | OAuth 2 + QBQL (REST-flavored SQL) |
| `netsuite` | GL | TBA + saved search / SuiteQL |

Each scaffold's docstring documents the credentials, rate limits,
schema gotchas, and pagination strategy.

## When NOT to write your own

- **Codat / Merge.dev / Rutter / Apideck / Knit.** If you have several
  ERPs to integrate and the per-vendor effort outweighs the aggregator
  fee, wrap the aggregator behind one closegate adapter. The
  aggregator's normalized schema becomes your `IngestedEntry` mapping.
- **CSV exports.** If you can get a clean CSV out of your ERP and the
  cadence is acceptable, the [generic CSV adapter](../integrations/csv-and-batch.md)
  is faster to wire than a custom API client.
- **One-off backfills.** Use `bring_your_own` — the explicit
  Python-function escape hatch — and don't make it a class.

## Patterns to follow

- **Idempotency.** Re-running `fetch_entries` for the same period
  must produce the same set of `IngestedEntry`s (modulo upstream
  changes). Use the upstream primary key as `source_id`; rely on
  closegate's idempotency-key store to dedupe.
- **Schema fingerprinting.** Bump `_SCHEMA_VERSION` whenever you
  change the column-mapping logic. Every audit row stamped with the
  old fingerprint replays cleanly; new rows land with the new one.
- **No background state.** `fetch_entries` is a generator — yield as
  you go. Don't hold pages in memory.
- **No long-lived connections.** Construct the upstream client
  inside `fetch_entries` and let it close. Concurrency is the
  engine's problem (`closegate_policy.locks`).
- **Surface errors via `health()`.** A missing token, expired OAuth,
  or 5xx storm shows up as `healthy=False` in the dashboard — don't
  raise from `__init__`.

## Where to go next

- [The IngestionAdapter contract](../integrations/overview.md) — the
  minimal docs version of this page
- [Stripe](../integrations/stripe.md) / [Plaid](../integrations/plaid.md)
  / [Mercury](../integrations/mercury.md) /
  [QuickBooks](../integrations/quickbooks.md) /
  [NetSuite](../integrations/netsuite.md) — the shipped scaffolds
- [Concurrency model](concurrency-model.md) — what the engine
  guarantees about your adapter under retry / restart
- [Extending closegate](extending-closegate.md) — the broader
  "developer hooks" map
