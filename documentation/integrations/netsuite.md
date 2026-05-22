---
title: Integrate NetSuite with closegate via SuiteTalk REST
description: Connect NetSuite to closegate for GL-side reconciliation. The NetSuiteAdapter pulls JournalEntry and AccountingTransaction records for mid-market ERPs.
schema_type: HowTo
---

# NetSuite

<div class="answer-box" markdown>
**Integrate NetSuite with closegate** to reconcile mid-market US ERP
data — Series-B-and-beyond SaaS, multi-entity holdcos, and pre-IPO
finance teams. closegate ships a
[`NetSuiteAdapter` scaffold](../for-engineers/adding-an-ingestion-adapter.md)
that pulls JournalEntry + AccountingTransaction records into the GL
side via SuiteTalk REST.
</div>

## SuiteTalk SOAP vs. REST vs. RESTlets

NetSuite has three integration APIs. closegate's scaffold targets
**SuiteTalk REST** because it has the simplest auth (TBA tokens), the
broadest object coverage post-2024 release notes, and is what NetSuite
themselves recommend for greenfield work. SOAP is legacy; RESTlets are
useful for custom workflows but require SuiteScript expertise.

## What closegate ingests

`JournalEntry`, `Deposit`, `JournalEntryLine`, and any
`AccountingTransaction` filtered by your saved-search ID. Yields one
`IngestedEntry` per line for line-grain reconciliation.

## Permissions needed

- **TBA (Token-Based Authentication)** enabled on an integration record:
  - `ACCOUNT_ID` (your NetSuite account, e.g. `123456_SB1` for sandbox)
  - `CONSUMER_KEY`, `CONSUMER_SECRET` (per integration record)
  - `TOKEN_ID`, `TOKEN_SECRET` (per user-role pair)
- A dedicated NetSuite role with permissions: View Journal Entries,
  View Accounts, View Subsidiaries (multi-subsidiary realms only).
- All five secrets stored in your secrets manager; closegate does NOT
  manage TBA rotation.

## Cadence

| Cadence | When to use |
|---|---|
| Hourly during close week | Default — the `5 req/sec` throttle handles this comfortably |
| Daily after 11pm subsidiary-local | Off-close-week steady state |
| On-demand | Adopter-triggered per-period re-pull when a saved search changes |

## Column mapping

| `IngestedEntry` field | NetSuite source |
|---|---|
| `entry_id` | `f"{Transaction.tranid}#{Line.line}"` (one per line) |
| `source_id` | same |
| `account_code` | `Line.account.refName` (numeric prefix) |
| `account_name` | `Line.account.refName` (full) |
| `amount` | `Decimal(str(Line.debit or -Line.credit))` |
| `currency` | `Transaction.currency.refName` |
| `counterparty` | `Line.entity.refName` if present |
| `reference` | `Transaction.tranid` |
| `ts` | `datetime.fromisoformat(Transaction.trandate)` |
| `entity_id` | `Line.subsidiary.id` (maps to your closegate entity id) |

## Saved search vs. SuiteQL

closegate adapters can use either:

- **Saved searches** — preferred when your finance team owns the search
  definition in NetSuite (they can change criteria without an engineer).
  Reference the internalId.
- **SuiteQL** — preferred for greenfield, version-controlled queries.
  Lives in your closegate adapter subclass.

The scaffold accepts a `saved_search_id` constructor param; SuiteQL
adopters override `fetch_entries` directly.

## Multi-subsidiary

Every NetSuite transaction line carries a `subsidiary` field. Map each
NetSuite subsidiary internal-id to a closegate `entity_id` (one row in
your `policy.yaml` `entities[]` block per subsidiary). closegate's
per-entity timezone, calendar, and cutoff policy use this directly,
including the multi-tz close-overlap warnings.

## Rate limit + governance

- SuiteTalk REST: ~5 req/sec per account.
- SuiteScript (RESTlets): 1000 governance units per call; long-running
  calls 2-hour ceiling.
- closegate's outbox + idempotency primitives keep retries safe.

## Wire-up checklist

- [ ] Integration record created with TBA enabled
- [ ] Dedicated role provisioned with view-only permissions
- [ ] All 5 TBA secrets in secrets manager
- [ ] Saved search created (or SuiteQL written) covering JournalEntry
- [ ] Subsidiary → entity_id mapping in `policy.yaml`
- [ ] Subclass `NetSuiteAdapter` per the module docstring
- [ ] Adapter health alert wired
- [ ] Sandbox round-trip validated before pointing at production

## See also

- [QuickBooks](quickbooks.md) — small-and-mid-market alternative
- [Multi-entity holdco starter policy](../policy-library/starter-policies/multi-entity-holdco.md)
- [Adapter overview](overview.md) — the IngestionAdapter contract
