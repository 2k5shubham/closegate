---
title: Starter policy — Japanese B2B SaaS
description: closegate starter policy.yaml for a Japan-incorporated B2B SaaS KK/GK — zero-decimal JPY, JP_TSE calendar, J-GAAP reporting, ¥1M materiality, NTA framing.
---

# Starter policy: Japanese B2B SaaS

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the Japanese B2B SaaS
archetype.** It fits a Japan-incorporated B2B SaaS company (typically
*kabushiki kaisha* / KK or *gōdō kaisha* / GK) that needs zero-decimal
JPY currency handling, `JP_BOJ` and `JP_TSE` calendars (Golden Week +
year-end multi-day closures), and J-GAAP / JMIS / IFRS reporting. It
diverges from the US SaaS starter on six specific knobs.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/jp-saas.yaml`](yaml/jp-saas.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Diverges from the [US SaaS starter](saas-startup.md) on six knobs:

- **Currency.** Base currency is **JPY** (¥) — a **zero-decimal**
  currency. closegate's per-currency precision (USD=2, JPY=0)
  honors this automatically; never write fractional yen in
  display, persistence, or audit.
- **Calendar.** Cash settlement on `JP_BOJ` (Bank of Japan civil-
  holiday adapter); trading-related work on `JP_TSE` (Tokyo Stock
  Exchange via JPX). **Golden Week (May 3-5)** + **year-end break
  (Dec 31 – Jan 3)** close the exchange for ~10 contiguous days
  twice a year; the matcher's `aged_exception` sweeper accounts for
  this automatically.
- **Reporting framework.** Defaults to **J-GAAP** (Japanese
  Generally Accepted Accounting Principles). Switch to **JMIS**
  (Japan's Modified International Standards) if you sit between
  J-GAAP and full IFRS, or to **IFRS** if you're listed and have
  voluntarily adopted IFRS.
- **Consumption tax (消費税 / shōhi-zei).** Sensitive-account
  tier on the consumption-tax control account (typically 2204 or
  2205 in your COA). Standard rate is 10% (8% for some food).
  Filing cycle: quarterly for most KKs; monthly if turnover above
  the threshold. The audit trail records which rate applied per
  invoice.
- **Tax authority text.** All audit-ready text refers to the
  **National Tax Agency (国税庁)** and the **Financial Services
  Agency (金融庁, FSA)**, not the IRS / SEC / PCAOB.
- **Statutory retention.** Japan's Companies Act + tax laws require
  10-year retention on accounting records. closegate's audit log
  + backup pipeline must be configured to meet this; the cold-
  storage policy in `policy.yaml` is the contract.

> **Status: scaffold (M5b alpha).** This file establishes the
> *shape* of a Japanese-jurisdiction policy. Full tested seed data
> + JP-specific anomaly cases + Japanese-language translation of
> the policy comments + a full J-GAAP equivalent of `COMPLIANCE.md`
> are scheduled. File requests at
> <https://github.com/esploro-group/closegate/discussions>.

## When to fork this

✅ Japan-incorporated single entity (KK or GK)
✅ Revenue in JPY; some USD secondary
✅ Operating account at a Japanese bank or Wise / Revolut Business
✅ Materiality in the ¥1,000,000–¥5,000,000 range
✅ Audited or aspiring-to-audit under J-GAAP, JMIS, or IFRS

❌ US-incorporated parent — use [`saas-startup.md`](saas-startup.md)
❌ EU OSS-VAT seller — use [`eu-saas.md`](eu-saas.md)

## The policy

```yaml
# policy.yaml — for a Japanese B2B SaaS KK
# Forked from documentation/policy-library/starter-policies/jp-saas.md
# Last reviewed: 2026-05-17 by Finance + External Audit (Big-4 Japan)

version: "1.1"

description: |
  日本SaaS株式会社 (Japan SaaS Inc.) close-week reconciliation policy.
  Reviewed by Finance + External Audit on 2026-05-17. Materiality
  threshold calibrated to ~1% of expected annual revenue and
  re-reviewed each fiscal year (typically Apr-Mar in Japan).
  Reporting framework: J-GAAP.

reporting_framework: "J_GAAP"   # alternatives: JMIS, IFRS

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. Consumption-tax (shōhi-zei) control account
  postings always require human review — NTA penalties for misclassified
  taxable supplies start at 10% of the underpaid tax + delay surcharge.

# ¥1,000,000 materiality. Japanese external-audit practice typically
# starts here for early-stage KKs and scales by revenue.
materiality_threshold_jpy: "1000000"
base_currency: "JPY"          # zero-decimal currency

strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_jpy: "1000000"

  - name: fuzzy_match
    auto_confirm: false
    notes: "Always requires human review."

  - name: multi_to_one
    auto_confirm: false
    notes: "Always requires human review."

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above ¥1,000,000."
  - "Segregation of duties: proposer ≠ confirmer at all times."
  - "Consumption-tax control account postings (typically 2204/2205) always require human review — NTA exposure."
  - "Exceptions older than 5 BoJ business days must be flagged for escalation. Golden Week + year-end breaks DO NOT count toward the 5-day clock."

account_sensitivity:
  "2204":
    reason: "Consumption tax control — NTA reporting risk"
    tier_override: T2
  "2205":
    reason: "Consumption tax — input vs output reconciliation"
    tier_override: T2

entities:
  - entity_id: "jp-parent"
    name: "日本SaaS株式会社 (Your Japan SaaS KK)"
    timezone: "Asia/Tokyo"
    cutoff_time: "23:59"
    calendar: "JP_BOJ"            # cash close (civil holidays)
    civil_calendar: "JP_BOJ"      # sub-ledger close
    exchange_calendar: "JP_TSE"   # for trading-related work
    base_currency: "JPY"
    corporate_number: "1234567890123"  # adopters fill in their own

aged_exception:
  threshold_business_days: 5
  calendar: "JP_BOJ"             # skip civil holidays + weekends
  on_aged: "escalate_to_financial_controller"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"

# Per-period retention — matches Companies Act + tax-law requirements.
audit_retention:
  cold_storage_years: 10
  reference: "Companies Act art. 432; Corporation Tax Act art. 126"
```

## Why these defaults

- **`JP_BOJ` for cash close** is what your bank uses for settlement.
  Banks observe national holidays (around 16 per year) plus
  weekends. The `holidays` Python library covers all national
  holidays; for prefecture-specific bank closures (rare but possible
  for old-line regional banks) register a custom adapter.
- **`JP_TSE` for exchange-related work** is the JPX trading
  calendar via `pandas-market-calendars`. Golden Week and year-end
  break add ~7 trading-day-closures the civil calendar doesn't.
- **`materiality_threshold_jpy: "1000000"`** = ~$6,700 USD at
  2026 rates. Calibrate against your annual revenue; the audit-
  committee conversation usually pins a different number.
- **Consumption-tax sensitivity** matters because NTA penalties
  apply per-transaction, not per-period. A miscoded series of
  zero-rated exports posted as standard-rated domestic supply can
  compound into millions of yen of NTA exposure before anyone
  notices.

## Compliance mapping

| US framing | JP framing |
|---|---|
| SOC 2 CC6.1 (logical access) | ISO 27001 A.9 (widely adopted in JP); ISMAP for government work |
| SOX 404 ICFR | J-SOX (Financial Instruments and Exchange Act art. 24-4-4); the auditor's standard ICFR walkthrough |
| PCAOB AS 1215 (audit documentation) | Japanese Auditing Standards Board (JABS) Auditing Standards |
| SEC 17 CFR 240.17a-4 retention | Companies Act art. 432 (10 years) + Corporation Tax Act art. 126 (7-10 years per record kind) |
| NIST AI RMF Agentic Profile | FSA AI Discussion Paper (Mar 2024); IPA AI Safety Institute (AISI) guidance |

The full JP control-mapping doc ships in M5b follow-up. Until
then, your audit team can read the
[US `COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
and apply the table above. The closegate audit log + the verbatim
`rule_text` framing aligns cleanly with J-SOX's narrative
expectations.

## Statutory + regulatory background (for non-JP readers)

- **NTA** (National Tax Agency / 国税庁) administers corporation
  tax + consumption tax (VAT-equivalent).
- **FSA** (Financial Services Agency / 金融庁) oversees J-SOX
  compliance for listed companies.
- **Companies Act** (会社法) art. 432 mandates 10-year record
  retention.
- **JPX** (Japan Exchange Group) operates Tokyo Stock Exchange
  (TSE) + Osaka Exchange (OSE).
- **BoJ** (Bank of Japan / 日本銀行) is the central bank; its
  business-day calendar drives interbank settlement.
- **J-GAAP / JMIS / IFRS** — three accounting frameworks; choose
  per your company's listing status + audit committee guidance.
- **Fiscal year** in Japan is conventionally April – March, not
  January – December. closegate doesn't assume calendar-year close;
  `entities[].fiscal_year_end` is the field to set.

_As-of: 2026-05_
