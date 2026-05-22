---
title: Integrate Plaid with closegate for multi-bank reconciliation
description: Connect Plaid to closegate to aggregate bank transactions across multiple institutions. The PlaidAdapter brings BANK-side entries into reconciliation.
schema_type: HowTo
---

# Plaid

<div class="answer-box" markdown>
**Integrate Plaid with closegate** as the standard bank-aggregation
layer for US fintech and SaaS finance teams. closegate ships a
[`PlaidAdapter` scaffold](../for-engineers/adding-an-ingestion-adapter.md)
to bring transactions across all the buyer's connected accounts into
the BANK side of the reconciliation workflow with a uniform schema.
</div>

## What closegate ingests

Plaid `Transaction` objects on the BANK side, joined to the GL cash
account during reconciliation. Each transaction includes posted
amount, ISO currency, merchant info, and the cross-reference to its
pending counterpart (so you can dedupe).

## Permissions needed

- A Plaid app (any tier — sandbox is free; development supports up to
  100 live items; production is per-item billed).
- ``PLAID_CLIENT_ID`` and ``PLAID_SECRET`` from <https://dashboard.plaid.com>.
- Per-bank ``access_token`` from the Link OAuth handshake — Link is a
  frontend concern that closegate does NOT provide. Use Plaid's
  React / iOS / Android SDKs to capture it once per bank, then persist
  the token in your secrets manager.
- Products to enable: ``transactions``. Optional: ``identity`` (for
  vendor-master joins), ``auth`` (for ACH routing/account number).

## Cadence

| Cadence | When to use |
|---|---|
| Webhook-augmented sync | **Default**. Subscribe to `TRANSACTIONS_SYNC_UPDATES_AVAILABLE`; trigger fetch from the handler. Near-realtime, no polling. |
| Hourly cron fallback | Defense in depth — if a webhook is missed, the next hourly cron catches it via the same `transactions_sync` cursor |
| Initial backfill | Plaid returns up to 24 months on the first sync; subsequent syncs are delta-only |

## Column mapping

| `IngestedEntry` field | Plaid source |
|---|---|
| `entry_id` | `transaction.transaction_id` |
| `source_id` | same |
| `account_code` | adopter-configured (default: `1120` for "Operating Bank") |
| `account_name` | adopter-configured (default: "Operating Bank") |
| `amount` | `Decimal(str(transaction.amount))` (Plaid returns floats — coerce via `str()` first) |
| `currency` | `transaction.iso_currency_code` (or `unofficial_currency_code` for crypto) |
| `counterparty` | `transaction.merchant_name` if present, else `transaction.name` |
| `reference` | `transaction.payment_meta.reference_number` |
| `ts` | `transaction.datetime` if present, else `transaction.date` at 00:00 UTC |

> **Sign convention.** Plaid amounts are positive for debits-from-account
> (money out) and negative for credits-to-account (money in) — the
> opposite of typical GL convention. The adapter author chooses how
> to flip; document the choice in the adapter subclass docstring.

## Pending vs. posted

Plaid emits a transaction in `pending: true` state, then re-emits it as
`pending: false` once posted (different `transaction_id`). The
`pending_transaction_id` field on the posted version cross-references
the pending one — adopters dedupe on this.

closegate's idempotency-key primitive makes a re-fetch safe even if the
adapter doesn't dedupe perfectly; the canonical key is
`(adapter='plaid', source_id=transaction_id)`.

## Validation

```sh
closegate ingest validate plaid --period 2026-04 --institution_id ins_109508
```

Checks: every posted transaction has a corresponding `pending_transaction_id`
on its pending sibling (or the pending was missed entirely); no orphan
pending transactions older than 5 BACS / Fed business days.

## Wire-up checklist

- [ ] Plaid app provisioned, products enabled
- [ ] Link integrated in your frontend; `access_token` captured + stored
- [ ] `PLAID_CLIENT_ID`, `PLAID_SECRET` in secrets manager
- [ ] Subclass `PlaidAdapter` and override `fetch_entries` (use
      `transactions_sync`, not `transactions_get`)
- [ ] Webhook endpoint registered for `TRANSACTIONS_SYNC_UPDATES_AVAILABLE`
- [ ] Cron fallback every hour
- [ ] Adapter health alert wired

## See also

- [Mercury](mercury.md) — alternative for US SaaS startups (single-bank case)
- [Adapter overview](overview.md) — the IngestionAdapter contract
