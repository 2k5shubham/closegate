# Pinecrest Holdings, Inc. — synthetic seed pack `holdco`

Fictional multi-entity holding company with three subsidiaries: a US parent, a UK sub, and a German sub. Exercises closegate's per-entity timezone + calendar policy (US_FEDERAL, UK_BACS, EU_TARGET2) and intercompany matching. Use this pack to demonstrate close-window overlap detection across jurisdictions.

This pack was generated deterministically by `seeds/generator.py` with `--seed 42`.
Re-running the generator with the same seed produces byte-identical output.

## Contents

- **120 GL entries** in `gl_entries.json`
- **122 SL entries** in `sl_entries.json`
- **11 labeled test cases** in `test_cases.json`
- **12 seeded anomalies** documented in `anomalies.md`
- Reconciliation policy in `matching_spec.json`
- Chart of accounts in `chart_of_accounts.json`
- Legal entities + tz/calendar policy in `entities.json`

## Sourcing

All names, amounts, and counterparties are synthetic. Counterparty names are public SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here as plausible illustrative labels — no relationship is claimed and no real transactions are represented. Chart of accounts patterns draw on public SaaS guides from [Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the [Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).
