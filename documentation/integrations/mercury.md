---
title: Integrate Mercury with closegate for bank reconciliation
description: Connect Mercury bank accounts to closegate for automated reconciliation. The MercuryAdapter pulls transactions as BANK-side entries for US SaaS startups.
schema_type: HowTo
---

# Mercury

<div class="answer-box" markdown>
**Integrate Mercury with closegate** to reconcile bank activity for US
YC and Series-A SaaS startups — closegate's ICP. The
[`MercuryAdapter` scaffold](../for-engineers/adding-an-ingestion-adapter.md)
fetches transactions for one or more Mercury accounts and yields them
as BANK-side entries, ready for matching against your GL.
</div>

## When to use Mercury vs. Plaid

| Use Mercury direct | Use Plaid |
|---|---|
| You bank with Mercury exclusively | You have multiple banks (Mercury + Brex + a regional credit line) |
| You want richer per-counterparty data | You want a uniform schema across banks |
| Your engineering team values simpler auth (one bearer token) | You want webhook-driven freshness |

Most Mercury-only US SaaS pilots start with the direct adapter.

## Permissions needed

- A read-only API token from <https://mercury.com/settings/tokens>
  with scope `read:transactions`.
- Stored as `MERCURY_API_TOKEN` in your secrets manager.

## Cadence

Mercury's API is offset-paginated and lacks a webhook delivery, so
**hourly cron** is the practical default. closegate's idempotency
primitive deduplicates re-fetches across periods.

## Column mapping

| `IngestedEntry` field | Mercury source |
|---|---|
| `entry_id` | `transaction.id` |
| `source_id` | same |
| `account_code` | adopter-configured (default: `1120`) |
| `account_name` | adopter-configured (default: "Operating Bank") |
| `amount` | `Decimal(transaction.amount)` (already string-encoded — no float risk) |
| `currency` | `"USD"` (Mercury is single-currency) |
| `counterparty` | `transaction.counterpartyName` |
| `reference` | `transaction.note` if present, else `transaction.bankDescription` |
| `ts` | `datetime.fromisoformat(transaction.postedAt)` (use `postedAt`, not `createdAt`) |

## Pending vs. posted

Mercury exposes both via the same endpoint with a `status` field
(`sent`, `pending`, `cancelled`, `failed`). closegate's BANK side
typically wants only `status == "sent"`.

## Validation

```sh
closegate ingest validate mercury --period 2026-04 --account_id <merc_id>
```

## Wire-up checklist

- [ ] Read-only token generated and scoped
- [ ] `MERCURY_API_TOKEN` stored
- [ ] Subclass `MercuryAdapter` per the module docstring
- [ ] Hourly cron wired
- [ ] Adapter health alert wired

## See also

- [Stripe](stripe.md) — pair with Mercury to reconcile Stripe payouts → Mercury deposits
- [Plaid](plaid.md) — multi-bank alternative
