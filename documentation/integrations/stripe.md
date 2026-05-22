---
title: Integrate Stripe with closegate for subledger reconciliation
description: Connect Stripe to closegate to reconcile SaaS revenue. The StripeAdapter pulls Charges, Refunds, and Payouts into the SL side for bank-deposit matching.
schema_type: HowTo
---

# Stripe

<div class="answer-box" markdown>
**Integrate Stripe with closegate** to reconcile the default payments
processor for US SaaS companies — where most B2B subscription revenue
lives in the subledger before it lands in the bank as a payout.
closegate ships a
[`StripeAdapter` scaffold](../for-engineers/adding-an-ingestion-adapter.md)
to bring Charges, Refunds, and Payouts into the reconciliation workflow.
</div>

## What closegate ingests

| Stripe object | closegate side | Purpose |
|---|---|---|
| `Charge` (succeeded) | SL | Subledger entries for revenue recognition + reconciliation against bank deposits |
| `Refund` | SL | Negative subledger entries (refunds reduce the same period's revenue) |
| `Payout` | SL | The Stripe → bank account transfer; reconciles against the Plaid / Mercury bank entry |

Each closegate `IngestedEntry` carries:

- The Stripe object ID as `source_id`
- The Stripe API version as part of `source_fingerprint` (so a
  Stripe API upgrade doesn't silently change the data shape)
- The original payload in the `raw` dict for auditor inspection

## Permissions needed

- A **restricted-scope read key** (`rak_live_*`), not a secret key
  (`sk_live_*`). closegate never needs write access.
- Scopes: `read:charges`, `read:refunds`, `read:payouts`, `read:balance_transactions`.

Generate at <https://dashboard.stripe.com/apikeys>; restrict by IP if
your closegate host has a static egress.

## How often to fetch

| Cadence | When to use |
|---|---|
| Hourly cron | Default — keeps the close-week dashboard fresh without burning rate limit |
| Webhook-triggered | If you need real-time exception flagging (e.g. a $50k charge crosses your materiality threshold and you want the controller paged immediately) |
| Daily batch | Pilot phase or air-gapped environments — the ingest CLI accepts a manual trigger |

## Column mapping

| `IngestedEntry` field | Stripe source |
|---|---|
| `entry_id` | `charge.id` (or `refund.id`, `payout.id`) |
| `source_id` | same as `entry_id` |
| `account_code` | adopter-configured (default: `1110` for "Stripe Receivable") |
| `account_name` | adopter-configured (default: "Stripe Receivable") |
| `amount` | `charge.amount / 100` for USD; consult the currency exponent registry for non-USD |
| `currency` | `charge.currency` (uppercased) |
| `counterparty` | `charge.customer.email` if present, else `charge.customer.id` |
| `reference` | `charge.invoice` if present, else `charge.description` |
| `ts` | `datetime.fromtimestamp(charge.created, tz=UTC)` |

## Validation

Round-trip your first month before going live:

```sh
closegate ingest validate stripe --period 2026-04 --account_id acct_xxx
```

The validator confirms: every charge's `amount + fee == net_to_bank`;
every payout sums to the bank deposit Plaid sees; no `charge.id`
collisions across periods.

## Wire-up checklist

- [ ] Restricted read-key generated, scoped, and stored in secrets manager
- [ ] `STRIPE_API_KEY` exported to closegate process (NOT in `.env`)
- [ ] Subclass `StripeAdapter` and override `fetch_entries` per the
      module docstring
- [ ] Run `closegate ingest validate stripe --period <YYYY-MM>`
- [ ] Wire the cron / webhook trigger
- [ ] Add a Grafana alert on `closegate_ingest_adapter_health{name="stripe"} == 0`

## See also

- [Mercury](mercury.md) — reconcile Stripe payouts → operating bank
- [QuickBooks](quickbooks.md) / [NetSuite](netsuite.md) — the GL side
- [Adapter overview](overview.md) — the IngestionAdapter contract
- [Adding an ingestion adapter](../for-engineers/adding-an-ingestion-adapter.md)
