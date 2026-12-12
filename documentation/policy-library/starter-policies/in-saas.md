---
title: Starter policy — Indian B2B SaaS
description: closegate starter policy.yaml for an India-incorporated B2B SaaS Pvt Ltd — INR base, IN_NSE calendar, Ind-AS reporting, ₹500K materiality, GST 2300 tagged.
---

# Starter policy: Indian B2B SaaS

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the Indian B2B SaaS
archetype.** It fits an India-incorporated B2B SaaS company (typically
a Private Limited Company / Pvt Ltd, or LLP for smaller firms) that
needs INR base currency with Indian-numeric grouping (1,23,45,678), a
Reserve Bank of India calendar, Ind-AS or Indian GAAP reporting, and
sensitive-account tagging on GST control accounts.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/in-saas.yaml`](yaml/in-saas.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Diverges from the [US SaaS
starter](saas-startup.md) on:

- **Currency.** Base currency is **INR** (₹) — uses the
  **Indian-numeric grouping** (1,23,45,678 not 12,345,678) at the
  presentation boundary. closegate's `Money.format_for_locale("en_IN")`
  handles this without adopter code.
- **Calendar.** Cash settlement on `IN_RBI` (Reserve Bank of India
  business days); equity / debt work on `IN_NSE` or `IN_BSE`. RBI
  publishes a separate state-level closure list per Holiday Act;
  the `holidays` library covers national + major state closures.
- **Reporting framework.** Defaults to **Ind-AS** (Indian
  Accounting Standards, converged with IFRS) if your revenue is
  above ₹250 crore (~$30M); else **Indian GAAP** (the AS series).
  Listed companies and most VC-funded scale-ups use Ind-AS.
- **GST (Goods and Services Tax).** Sensitive-account tier on the
  GST control accounts: input GST, output CGST/SGST/IGST. GST is
  India's federal + state VAT-equivalent with five tax slabs (0,
  5, 12, 18, 28%). Monthly filings (GSTR-1, GSTR-3B); annual
  reconciliation (GSTR-9). Miscoding compounds quickly.
- **Tax authority text.** All audit-ready text refers to **CBDT**
  (Central Board of Direct Taxes), **CBIC** (Central Board of
  Indirect Taxes & Customs), **MCA** (Ministry of Corporate
  Affairs), and **ICAI** (Institute of Chartered Accountants of
  India).
- **Statutory retention.** Companies Act 2013 art. 128(5) requires
  8-year retention; the audit-committee policy may set longer.

> **Status: scaffold (M5b alpha).** Same caveat as
> [`jp-saas.md`](jp-saas.md) — shape established, full per-
> jurisdiction starter pack + Hindi translation + Ind-AS
> compliance mapping on the M5b roadmap. File requests at
> <https://github.com/esploro-group/closegate/discussions>.

## When to fork this

✅ India-incorporated single entity (Pvt Ltd or LLP)
✅ Revenue in INR; some USD secondary (offshore service exports
   common for Indian SaaS)
✅ Operating account at an Indian bank or Razorpay business banking
✅ Materiality in the ₹10,00,000–₹50,00,000 range (10-50 lakh)
✅ Audited or aspiring-to-audit under Ind-AS or Indian GAAP

❌ US-incorporated parent ("Delaware C-Corp + India ops" — most
   YC India companies) — use [`saas-startup.md`](saas-startup.md)
   for the US parent + this one for the India sub
❌ EU OSS-VAT seller — use [`eu-saas.md`](eu-saas.md)

## The policy

```yaml
# policy.yaml — for an Indian B2B SaaS Pvt Ltd
# Forked from documentation/policy-library/starter-policies/in-saas.md
# Last reviewed: 2026-05-17 by Finance + Statutory Auditor (Big-4 India)

version: "1.1"

description: |
  Your India SaaS Pvt Ltd close-week reconciliation policy.
  Reviewed by Finance + Statutory Auditor on 2026-05-17. Materiality
  calibrated to ~1% of expected annual revenue and re-reviewed each
  fiscal year (Apr-Mar). Reporting framework: Ind-AS.

reporting_framework: "IND_AS"   # alternatives: INDIAN_GAAP, IFRS

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. GST control account postings always
  require human review — CBIC penalties for misclassified taxable
  supplies start at 100% of the underpaid tax for repeat offences.

# ₹10,00,000 = ₹10 lakh ≈ $12,000 USD materiality.
materiality_threshold_inr: "1000000"
base_currency: "INR"

strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_inr: "1000000"

  - name: fuzzy_match
    auto_confirm: false
    notes: "Always requires human review."

  - name: multi_to_one
    auto_confirm: false
    notes: "Always requires human review."

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above ₹10,00,000."
  - "Segregation of duties: proposer ≠ confirmer at all times."
  - "GST control accounts (typically 2208–2212) always require human review — CBIC exposure."
  - "Exceptions older than 5 RBI business days must be flagged for escalation. Diwali / Holi / Independence Day clusters DO NOT count toward the 5-day clock."

account_sensitivity:
  "2208":
    reason: "Input GST control — eligibility + reversal tracking"
    tier_override: T2
  "2210":
    reason: "Output CGST — central GST liability"
    tier_override: T2
  "2211":
    reason: "Output SGST — state GST liability"
    tier_override: T2
  "2212":
    reason: "Output IGST — integrated GST (inter-state)"
    tier_override: T2

entities:
  - entity_id: "in-parent"
    name: "Your India SaaS Pvt Ltd"
    timezone: "Asia/Kolkata"
    cutoff_time: "23:59"
    calendar: "IN_RBI"           # cash close (RBI business days)
    exchange_calendar: "IN_NSE"  # for equity/debt-related work
    base_currency: "INR"
    cin: "U72200KA2020PTC123456"  # MCA Corporate Identification Number

aged_exception:
  threshold_business_days: 5
  calendar: "IN_RBI"
  on_aged: "escalate_to_financial_controller"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"

# Per-period retention — Companies Act 2013 sets 8 years minimum.
audit_retention:
  cold_storage_years: 8
  reference: "Companies Act 2013 art. 128(5); Income Tax Act art. 44AA"
```

## Why these defaults

- **`IN_RBI` for cash close** is what your bank uses for NEFT/RTGS
  settlement. RBI publishes a holiday list per year; state-level
  variation matters (e.g. Maharashtra Day in Mumbai). The
  `holidays` library covers national + major state closures.
  Adopters with state-specific bank-branch closures should
  register a custom adapter with `subdiv="MH"` (Maharashtra) etc.
- **`IN_NSE` and `IN_BSE` distinct** because while they share
  most holidays they don't always — e.g. NSE/BSE sometimes
  re-open after a bandh (strike-day closure) at different times.
- **`materiality_threshold_inr: "1000000"`** (₹10 lakh ≈
  $12,000). Indian audit practice often starts lower than US
  peers at comparable revenue scale; the auditor will pin a
  number against your turnover.
- **GST sensitivity** matters because India's GST is the most
  active VAT regime in the world — monthly returns, separate
  central / state / integrated breakdowns, eligible vs ineligible
  input credit. Even small misclassifications compound monthly
  until annual reconciliation surfaces them.

## Indian-numeric grouping (important for display)

INR amounts render with **Indian-numeric grouping** at the
presentation boundary, not Western-style:

```
12345678.90 INR rendered as en_IN: ₹1,23,45,678.90
12345678.90 INR rendered as en_US: ₹12,345,678.90
```

closegate's `Money.format_for_locale("en_IN")` handles this via
`babel.numbers`. The wire format is always a Decimal-canonical
string (`"12345678.90"`); the rendering layer is the only place
locale-specific grouping applies.

This matters because finance teams in India read amounts as
"1.23 crore" (a crore = 10 million = 1,00,00,000) or "12.34 lakh"
(a lakh = 100 thousand = 1,00,000). A Western grouping reads
unnaturally to the audit team and slows review.

## Compliance mapping

| US framing | IN framing |
|---|---|
| SOC 2 CC6.1 (logical access) | ISO 27001 A.9 (widely used in IN IT services); MeitY guidelines |
| SOX 404 ICFR | CARO 2020 (Companies Auditor's Report Order) — Internal Financial Controls section |
| PCAOB AS 1215 (audit documentation) | ICAI Auditing Standards (SAs); SA 230 in particular |
| SEC 17 CFR 240.17a-4 retention | Companies Act 2013 art. 128(5) (8 years); Income Tax Act art. 44AA + 92D |
| NIST AI RMF Agentic Profile | NITI Aayog AI Discussion Paper; RBI 2024 Guidelines on Use of AI/ML in Financial Services |

The full IN control-mapping doc ships in M5b follow-up. Until
then, your statutory auditor can read the
[US `COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
and apply the table above.

## Statutory + regulatory background (for non-IN readers)

- **CBDT** (Central Board of Direct Taxes) — direct taxation
  (corporation tax, income tax).
- **CBIC** (Central Board of Indirect Taxes & Customs) — GST,
  customs.
- **MCA** (Ministry of Corporate Affairs) — registry of companies;
  enforces Companies Act 2013.
- **ICAI** (Institute of Chartered Accountants of India) — sets
  auditing standards; equivalent to the US AICPA.
- **RBI** (Reserve Bank of India) — central bank; bank-business-
  day source of truth.
- **NSE** (National Stock Exchange) / **BSE** (Bombay Stock
  Exchange) — two competing exchanges; NSE is larger by volume.
- **Ind-AS / Indian GAAP / IFRS** — three frameworks. Ind-AS is
  converged with IFRS; Indian GAAP is the older standard for
  smaller firms; full IFRS is rare in India.
- **Fiscal year** in India is **April – March** (same as Japan),
  not January – December. closegate doesn't assume calendar-year
  close; set `entities[].fiscal_year_end` accordingly.
- **The lakh / crore convention** matters for review speed even
  if the storage format stays as a Decimal string. Always render
  via `Money.format_for_locale("en_IN")` or `"hi_IN"` in adopter
  UIs targeting Indian users.

_As-of: 2026-05_
