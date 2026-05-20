# Northwind Software, Inc. — synthetic seed pack `saas`

Fictional US-incorporated B2B SaaS company with Stripe-collected revenue, Mercury banking, AWS/Datadog/GitHub spend, and a single US entity. All names, amounts, and counterparties are synthetic — generated via `faker` against a fixed seed.

This pack was generated deterministically by `seeds/generator.py` with `--seed 42`.
Re-running the generator with the same seed produces byte-identical output.

## Contents

- **153 GL entries** in `gl_entries.json`
- **157 SL entries** in `sl_entries.json`
- **11 labeled test cases** in `test_cases.json`
- **12 seeded anomalies** documented in `anomalies.md`
- Reconciliation policy in `matching_spec.json`
- Chart of accounts in `chart_of_accounts.json`
- Legal entities + tz/calendar policy in `entities.json`

## Sourcing

All names, amounts, and counterparties are synthetic. Counterparty names are public SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here as plausible illustrative labels — no relationship is claimed and no real transactions are represented. Chart of accounts patterns draw on public SaaS guides from [Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the [Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).
