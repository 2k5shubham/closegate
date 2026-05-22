---
title: Integrate QuickBooks Online with closegate for GL reconciliation
description: Connect QuickBooks Online to closegate for SMB GL reconciliation. The QuickBooksAdapter pulls JournalEntry records into the GL side at line granularity.
schema_type: HowTo
---

# QuickBooks Online

<div class="answer-box" markdown>
**Integrate QuickBooks Online with closegate** to reconcile the
most-deployed US small-and-mid-market GL — over 7 million subscriber
companies as of 2025. closegate ships a
[`QuickBooksAdapter` scaffold](../for-engineers/adding-an-ingestion-adapter.md)
that pulls JournalEntry records into the GL side at line granularity,
the way auditors think.
</div>

## What closegate ingests

`JournalEntry` objects via the QBO Accounting API. Each entry has 1+
lines; closegate yields one `IngestedEntry` per line so the matcher
can reconcile at line granularity (the way auditors think).

## Permissions needed

- Intuit Developer app at <https://developer.intuit.com> (sandbox is
  free; production requires Intuit's review).
- Complete the OAuth 2.0 flow once per QBO realm. Persist:
  - `access_token` (1-hour TTL — refresh in flight)
  - `refresh_token` (100-day TTL — refresh on each use; **NEW token
    issued every refresh**, so your secret manager must support
    rolling)
  - `realmId` (a.k.a. company ID)
- Scope: `com.intuit.quickbooks.accounting`

## Cadence

| Cadence | When to use |
|---|---|
| Daily cron after 11pm local | **Default**. QBO is "edited all day; finalized at end of day"; pull once after the close cutoff |
| Hourly during close week | Operational mode for the last 5 days of the period |
| On-demand | Adopter-triggered when an exception requires re-fetch of a specific entry |

## Column mapping

| `IngestedEntry` field | QBO source |
|---|---|
| `entry_id` | `f"{JournalEntry.Id}#{Line.Id}"` (one entry per line) |
| `source_id` | same |
| `account_code` | `Line.JournalEntryLineDetail.AccountRef.value` |
| `account_name` | `Line.JournalEntryLineDetail.AccountRef.name` |
| `amount` | `Decimal(str(Line.Amount))` — flip sign if `PostingType == "Credit"` |
| `currency` | `JournalEntry.CurrencyRef.value` (omitted for single-currency realms; default to `USD`) |
| `counterparty` | `Line.JournalEntryLineDetail.Entity.EntityRef.name` if present |
| `reference` | `JournalEntry.DocNumber` |
| `ts` | `datetime.fromisoformat(JournalEntry.TxnDate)` at 00:00 in realm timezone |
| `entity_id` | adopter-configured per realm |

## QBQL pagination

The Query Language is REST-flavored SQL. Standard idiom:

```sql
SELECT * FROM JournalEntry
WHERE TxnDate >= '2026-04-01'
  AND TxnDate <= '2026-04-30'
STARTPOSITION 1 MAXRESULTS 1000
```

Walk `STARTPOSITION` in pages of 1000 until the response has fewer
than `MAXRESULTS` rows.

## Multi-currency

QBO's multi-currency feature is per-realm; if enabled, every line
carries `CurrencyRef`. closegate's per-currency precision and FX
machinery handle the rest. If your realm is single-currency, the
field is omitted from API responses.

## Wire-up checklist

- [ ] Intuit Developer app created; sandbox tested
- [ ] OAuth 2.0 flow completed; tokens stored in rolling-secret manager
- [ ] `realmId` recorded
- [ ] Subclass `QuickBooksAdapter` per the module docstring
- [ ] Daily cron at 11pm realm-local time wired
- [ ] Adapter health alert wired
- [ ] Refresh-token rotation tested (force-rotate weekly during pilot)

## See also

- [NetSuite](netsuite.md) — mid-market alternative
- [Adapter overview](overview.md) — the IngestionAdapter contract
- [Adding an ingestion adapter](../for-engineers/adding-an-ingestion-adapter.md)
