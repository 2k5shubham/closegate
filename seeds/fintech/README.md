# Lumen Pay, Inc. — synthetic seed pack `fintech`

Fictional US-incorporated payments processor. Customer funds are held in segregated bank accounts (1030, sensitivity=forced_human); the company recognizes revenue from interchange + spread on FX settlement. Counterparty names are generic placeholders (Bank-A, Custodian-N) — no real institution is referenced. This pack mirrors the *shape* of high-volume payments-processor reconciliation without using any branded counterparty or proprietary terminology.

This pack was generated deterministically by `seeds/generator.py` with `--seed 42`.
Re-running the generator with the same seed produces byte-identical output.

## Contents

- **153 GL entries** in `gl_entries.json`
- **158 SL entries** in `sl_entries.json`
- **11 labeled test cases** in `test_cases.json`
- **12 seeded anomalies** documented in `anomalies.md`
- Reconciliation policy in `matching_spec.json`
- Chart of accounts in `chart_of_accounts.json`
- Legal entities + tz/calendar policy in `entities.json`

## Sourcing

All names, amounts, and counterparties are synthetic. Counterparty names are public SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here as plausible illustrative labels — no relationship is claimed and no real transactions are represented. Chart of accounts patterns draw on public SaaS guides from [Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the [Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).
