# Pacific Rim Holdings, Inc. — synthetic seed pack `apac-holdco`

Fictional 5-entity APAC holdco: US parent + JP + IN + AU + SG subs. Multi-currency (USD/JPY/INR/AUD/SGD), multi-calendar (US_FEDERAL / JP_TSE / IN_NSE / AU_ASX / civil-SG), full intercompany web. The flagship M7 multi-jurisdiction reference workflow — demonstrates per-entity policy overrides, the IC matcher's 1500-X ↔ 2500-X pairing across 4 sub-entities, and dynamic FX through the ECB or fixed-table adapter.

This pack was generated deterministically by `seeds/generator.py` with `--seed 42`.
Re-running the generator with the same seed produces byte-identical output.

## Contents

- **224 GL entries** in `gl_entries.json`
- **208 SL entries** in `sl_entries.json`
- **11 labeled test cases** in `test_cases.json`
- **12 seeded anomalies** documented in `anomalies.md`
- Reconciliation policy in `matching_spec.json`
- Chart of accounts in `chart_of_accounts.json`
- Legal entities + tz/calendar policy in `entities.json`

## Sourcing

All names, amounts, and counterparties are synthetic. Counterparty names are public SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here as plausible illustrative labels — no relationship is claimed and no real transactions are represented. Chart of accounts patterns draw on public SaaS guides from [Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the [Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).
