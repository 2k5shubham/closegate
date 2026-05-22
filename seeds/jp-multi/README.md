# Sakura Holdings KK — synthetic seed pack `jp-multi`

Fictional Japan-parent + India-subsidiary holdco. JP parent uses JPY (zero-decimal) and the JP_TSE trading calendar; IN sub uses INR and the IN_NSE calendar. Demonstrates closegate's M7 IC matcher (1500-X ↔ 2500-X account-code-pair convention) + multi-currency FX adapter across JPY/INR. Use this pack to demonstrate cross-Asia intercompany pairing without the US-parent baggage of the holdco pack.

This pack was generated deterministically by `seeds/generator.py` with `--seed 42`.
Re-running the generator with the same seed produces byte-identical output.

## Contents

- **107 GL entries** in `gl_entries.json`
- **104 SL entries** in `sl_entries.json`
- **11 labeled test cases** in `test_cases.json`
- **12 seeded anomalies** documented in `anomalies.md`
- Reconciliation policy in `matching_spec.json`
- Chart of accounts in `chart_of_accounts.json`
- Legal entities + tz/calendar policy in `entities.json`

## Sourcing

All names, amounts, and counterparties are synthetic. Counterparty names are public SaaS infrastructure providers (Stripe, AWS, Datadog, GitHub, Mercury, Gusto) used here as plausible illustrative labels — no relationship is claimed and no real transactions are represented. Chart of accounts patterns draw on public SaaS guides from [Beancount.io](https://beancount.io/), [Zuora](https://www.zuora.com/), and the [Acrux Advisory SaaS deferred revenue guide](https://www.acruxadvisory.com/).
