---
title: Where closegate data comes from — the ingestion adapter contract
description: How closegate stays out of the ingestion-platform market by defining a clean adapter contract — batch file, pull/poll, or push/webhook — and wrapping aggregators like Codat or Merge.dev behind it.
---

# Where data comes from

<div class="answer-box" markdown>
**closegate is not an ingestion platform.** The integrations market — Codat, Merge.dev, Rutter, Apideck, Knit — is well-funded, and that is not where adopting a finance-agent framework adds value. closegate's job is to define a clean **ingestion adapter contract**, ship reference adapters for the highest-volume sources (CSV, JSON seed, Stripe, NetSuite), and let users wrap any aggregator behind that contract. Three ingestion modes — batch file, pull/poll, push/webhook — all reduce to one Python protocol.
</div>

## The contract

Every ingestion source — a CSV file, the Stripe API, a NetSuite SuiteTalk
connection, a custom internal API — implements one Python protocol:

```python
class IngestionAdapter(Protocol):
    name: str
    source_kind: SourceKind          # GL | SUBLEDGER | BANK | INVOICE | EXPENSE | PAYROLL | TAX

    def list_periods(self) -> list[Period]: ...
    def fetch_entries(
        self, period: Period, *, since: datetime | None
    ) -> Iterator[IngestedEntry]: ...
    def health(self) -> AdapterHealth: ...
    def schema_fingerprint(self) -> str: ...
```

Every entry that lands in closegate carries provenance fields — `source_adapter`,
`source_id`, `source_fingerprint`, `ingested_at_utc` — so the audit trail can
answer "where did this row come from, and was the upstream schema the same as
today?" for any historical decision. PCAOB / SOX inspectors love this.

## Three ingestion modes

| Mode | When to use | Reference adapter |
|---|---|---|
| **Batch file** | One-off pilots, air-gapped environments, audit re-runs | `closegate_engine.ingest.csv`, `closegate_engine.ingest.json_seed` |
| **Pull / poll** | Vendor APIs without push (QuickBooks, NetSuite, Xero, Sage Intacct, Stripe) | M3 |
| **Push / webhook** | Real-time event sources (Stripe webhooks, Plaid Transactions Webhook, ACH return files) | M3 |

All three reduce to the same `IngestionAdapter` contract — closegate's
state machines, gate, and audit log don't care which mode the data
arrived through.

## Reference adapters shipped today (M0)

| Adapter | What it reads | Use for |
|---|---|---|
| `json_seed` | The synthetic seed packs (saas, acme, holdco, fintech) | Demos, pilots, development |
| `csv` | Generic CSV with explicit column-mapping config | The long tail — any ERP can export CSV |
| `bring_your_own` | A Python function the user supplies | Internal APIs without an off-the-shelf adapter |

## Reference adapters coming in M3

When the AP 3-way match workflow ships, real-vendor adapters land:

- `stripe` — payments + refunds + payouts via Stripe Reporting API
- `plaid` — bank transactions via Plaid
- `mercury` — Mercury bank (popular with US SaaS startups)
- `quickbooks` — QuickBooks Online (most-deployed US small/mid GL)
- `netsuite` — NetSuite SuiteTalk (mid-market default)
- `codat` and `merge` — wrap the aggregators for multi-ERP customers

## Where the four synthetic seed packs come from

`seeds/generator.py` is a **deterministic** `faker` + `numpy` script — no
LLM, no fetch. Identical input seed → byte-identical output. CI re-runs
it for reproducibility.

The original Kraken seed (preserved during the rename) provided the
statistical template — row counts (~153 GL, ~153 SL), amount
distributions, materiality bucketing, anomaly density, timing-skew
patterns. The generator mimics the *shape* without copying any *content*.

Realism is grounded in cited public sources:

- **Charts of accounts** from Beancount.io, Acrux SaaS guide, Zuora SaaS accounting standard
- **FX rates** from FRED (Federal Reserve Economic Data, public)
- **Tax thresholds & rounding rules** from IRS Publication 17 (US) and per-jurisdiction sources
- **Vendor names** are public SaaS infrastructure providers (AWS, Datadog, GitHub, Mercury, Stripe, Gusto) used as plausible illustrative labels — no relationship is claimed
- **Counterparty names** for acme/holdco/fintech are deliberately fictional (Bank-A, Vendor 042, Pinecrest Holdings, Custodian-N)

Each pack ships an `anomalies.md` that documents the 12–15 hand-designed
adversarial cases — above-materiality matches, vendor bank-change
attempts, fat-finger amounts, multi-tz close overlaps — so users can see
exactly what's being seeded and why.

## Where real customers source their data

| Use case | Most common US sources |
|---|---|
| **General ledger** | NetSuite, QuickBooks Online, Xero, Sage Intacct, Microsoft Dynamics 365 BC, custom ledger |
| **Bank / cash** | Plaid, Mercury, Modern Treasury, direct bank SFTP, BAI2 / MT940 files |
| **AR / payments** | Stripe, Recurly, Chargebee, Maxio, Tabs.com, direct bank deposits |
| **AP / spend** | Ramp, Brex, Bill.com, Tipalti, AvidXchange |
| **Payroll** | Gusto, Rippling, ADP, Paychex |
| **Expense** | Ramp, Brex, Expensify, Concur |
| **Tax** | Anrok (sales tax), Avalara, TaxJar |

Each will eventually get an `integrations/<source>.md` doc page explaining
ingestion, frequency, permissions, column mapping, and how to validate
the round-trip.

## The data readiness checklist

Before your finance team pilots closegate, ask:

1. **Do you have ≥3 months of GL exported as JSON or CSV?**  *(Most teams do.)*
2. **Do you have a corresponding subledger or bank feed for the same period?**  *(Without one, there's nothing to reconcile against.)*
3. **Are amounts in a single currency, or do you need FX?**  *(Single-currency is M0; multi-currency FX adapters are M3.)*
4. **Do you have a counterparty / vendor master?**  *(Helps but not strictly required — fuzzy matching can work on reference + amount.)*
5. **Are your entities split into separate legal-entity ledgers?**  *(If yes, the holdco pack pattern applies — per-entity tz/calendar.)*

If you can answer yes to 1+2, you can start a pilot today. The other three
shape the pilot scope.

## Where to go next

- [30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md) — the full pilot conversation
- [The reconciliation workflow](../workflows/reconciliation/overview.md) — what closegate does with your data
- [Architecture at a glance](../for-engineers/architecture-at-a-glance.md) — for engineers building a custom connector
