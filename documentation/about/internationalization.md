---
title: closegate internationalization — UK, EU, APAC jurisdiction support
description: How closegate ships US-first while keeping money, calendar, timezone, and policy layers jurisdiction-extensible for UK, EU, JP, and IN deployments.
---

# Internationalization

<div class="answer-box" markdown>
**closegate launches US-first by deliberate choice.** Regulatory
pressure (SOX 404, PCAOB, SOC 2, NIST AI RMF) is concentrated in 2026
US finance-team adoption, and the framework lands in a single
jurisdiction cleanly before fragmenting attention. The architecture is
already jurisdiction-extensible — money, calendars, timezones, and
policy are all locale-aware — and M5b broadens UK / EU / JP / IN
coverage post-traction.
</div>

## What's already jurisdiction-extensible

The architecture *now* supports international use without refactor —
M5b is a **content + locale** exercise, not a code one:

| Layer | What's already there |
|---|---|
| Money | `closegate_policy.money.Money` is currency-aware; ISO 4217 registry; per-currency precision (USD=2, JPY=0, KWD=3) |
| Calendar | `Calendar` enum already includes `EU_TARGET2`, `UK_BACS`, `JP_BOJ`, `US_FEDERAL`, `US_NYSE`, `US_SIFMA`, `CIVIL_<ISO_2>` |
| Timezone | `zoneinfo` (PEP 615) + bundled `tzdata` for Windows; per-entity `(timezone, cutoff_time, calendar)` is a first-class config |
| Multi-entity | Per-entity overlap warnings flag transactions that straddle period boundaries across timezones |
| Policy | Every threshold, sensitive account, and SoD rule lives in `policy.yaml` — no jurisdiction is hard-coded in the engine |
| Display | `Intl.NumberFormat` (frontend) + `babel.numbers` (Python) for locale-specific currency rendering |
| Docs | mkdocs i18n plugin already scaffolded in `mkdocs.yml`; locale-suffixed page files are picked up automatically |

## What ships now (M5b complete)

**Four** scaffold-quality jurisdiction starter policies:

- [UK B2B SaaS starter policy](../policy-library/starter-policies/uk-saas.md) — GBP, BACS, FRS 102, HMRC framing, VAT control sensitivity
- [EU B2B SaaS starter policy](../policy-library/starter-policies/eu-saas.md) — EUR, TARGET2, IFRS for SMEs / HGB, OSS-VAT sensitivity, GDPR Art. 22 framing
- [JP B2B SaaS starter policy](../policy-library/starter-policies/jp-saas.md) — JPY zero-decimal, JP_BOJ + JP_TSE calendars, J-GAAP / J-SOX, consumption-tax sensitivity
- [IN B2B SaaS starter policy](../policy-library/starter-policies/in-saas.md) — INR Indian-numeric grouping, IN_RBI + IN_NSE calendars, Ind-AS, GST control sensitivity

**Live i18n** — the `mkdocs-static-i18n` plugin is enabled in
`mkdocs.yml` with 5 locales (`en` / `en-GB` / `de` / `fr` / `ja`).
Localized landing pages exist today for each locale; per-page
translations land as `<page>.<locale>.md` files and the plugin
falls back to English for any page without a translation.

**Currency display** — `Money.format_for_locale(locale)` ships with
51 pinned regression tests across USD / EUR / GBP / JPY / INR for
all 7 supported locales. JPY zero-decimal + INR Indian-numeric
grouping (1,23,45,678 not 12,345,678) work out of the box.

**Multi-jurisdiction reference workflow** — the
[Pinecrest Holdings holdco walkthrough](../workflows/multi-jurisdiction/walkthrough.md)
demonstrates the per-entity timezone + calendar + currency machinery
end-to-end across US + UK + DE entities.

**Four localized day-in-the-life narratives** — UK / DE / IN / JP
controllers, mirroring the US SaaS-startup case study voice with
jurisdiction-specific framing.

**Four new calendar adapters** for APAC:

- `JP_TSE` — Tokyo Stock Exchange (Golden Week + year-end break)
- `IN_NSE` — National Stock Exchange of India
- `IN_BSE` — Bombay Stock Exchange
- `IN_RBI` — Reserve Bank of India bank-business days

## What ships in M5b

Per the [roadmap](roadmap.md):

| Item | Scope |
|---|---|
| Documentation i18n | Translate Tier 1 pages into `en-GB`, `de-DE`, `fr-FR`, `ja-JP`. Crowdsourced + LLM-assisted draft, hire reviewer per locale. |
| UK policy library | HMRC sales-tax thresholds; FRS 102 vs IFRS routing; BACS calendar; ICAEW / FRC audit framing |
| EU policy library | OSS one-stop-shop; IFRS framing; GDPR Article 22 framing for HITL; per-country civil calendars |
| APAC policy library | J-GAAP; IFRS for India / Singapore; JPY + INR precision; BoJ / RBI calendars |
| Per-jurisdiction `COMPLIANCE.md` | Mirror the US `COMPLIANCE.md` structure for UK / EU / JP / IN |
| Localized "day-in-the-life" narratives | UK / EU / JP / IN versions feel native, not translated |
| Multi-jurisdiction reference workflow | "Global SaaS with US parent + UK + DE subs" walkthrough exercising the per-entity tz/calendar/policy machinery |
| Calendar adapters | BACS (UK), TARGET2 (EU — already wired), TSE (JP), NSE/BSE (IN) |
| Currency display localization | Per-locale Money rendering tests |
| Regional partnership outreach | UK / EU CFO communities; Indian SaaS finance community; J-GAAP-focused JP firms |

## How to contribute a translation today

The full localization pipeline isn't live yet, but you can submit
content that will land cleanly when M5b ships:

1. Fork the repo
2. Add `<page>.<locale>.md` next to the English file. Example:
   `documentation/index.de.md`, `documentation/concepts/the-policy-gate.fr.md`.
3. Open a PR. Even partial translations are welcome — the i18n plugin
   falls back to English for any page without a locale-suffixed file.

For policy-library and reference content (jurisdiction-specific, not
just translated), please open a [GitHub Discussion](https://github.com/esploro-group/closegate/discussions)
first so we can coordinate framing with your local audit norms.

## Why US-first?

Three reasons, candidly:

1. **Regulatory pressure.** SOX 404, PCAOB, SOC 2, and the NIST AI RMF
   Agentic Profile create the strongest push for the policy-gate
   pattern in 2026. UK + EU adoption pressure is a year or two behind.
2. **Ecosystem density.** The OSS-savvy YC / Series-A finance teams
   most likely to fork closegate are concentrated in US dollars,
   QuickBooks / NetSuite, Stripe / Mercury / Plaid integrations.
3. **Vendor narrative.** The agentic competition (Ramp, Brex,
   BlackLine, FloQast, Numeric) is racing US-first; the OSS positioning
   lands cleaner when it's directly comparable.

International expansion is the next chapter, not a deferred chore.
