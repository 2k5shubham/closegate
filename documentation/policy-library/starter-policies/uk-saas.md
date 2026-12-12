---
title: Starter policy — UK B2B SaaS
description: closegate starter policy.yaml for a UK-incorporated B2B SaaS Ltd — GBP base, UK_BACS calendar, FRS 102 reporting, £8K materiality, HMRC / ICAEW framing.
---

# Starter policy: UK B2B SaaS

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the UK B2B SaaS archetype.**
It fits a UK-incorporated B2B SaaS company that needs GBP base
currency, the `UK_BACS` three-day cycle for bank cutoffs, England +
Wales bank holidays (with Scotland / NI siblings), FRS 102 reporting
(or full IFRS above £36m turnover), sensitive-account tagging on the
VAT control account, and audit text that refers to HMRC and FRC.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/uk-saas.yaml`](yaml/uk-saas.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Diverges from the [US SaaS starter](saas-startup.md) on six
specific knobs:

- **Currency.** Base currency is GBP, not USD; the materiality threshold
  is set in GBP.
- **Calendar.** Bank cutoffs follow `UK_BACS` (BACS three-day cycle),
  not `US_FEDERAL`. England + Wales bank holidays via the `holidays`
  library; Scotland + NI variants ship as siblings.
- **Reporting framework.** Defaults to FRS 102 framing; switch the
  `reporting_framework` knob to `IFRS` if you sit above the £36m
  turnover threshold or have publicly-traded debt.
- **VAT.** Sensitive-account tier on the VAT control account (often
  2200/2201 in Sage / Xero defaults) so any AI-proposed posting touches
  HITL.
- **Tax authority text.** All audit-ready text refers to **HMRC** and
  the **FRC**, not the IRS / SEC / PCAOB.
- **Materiality bands.** UK practice tends slightly lower than US for
  comparable revenue scale; the defaults below reflect the typical
  ICAEW-trained external-audit conversation.

> **Status: scaffold (M5b alpha).** This file establishes the *shape* of
> a UK-jurisdiction policy. The full per-jurisdiction starter pack —
> tested seed data, jurisdiction-specific anomaly cases, and a UK
> equivalent of `COMPLIANCE.md` mapped to ISA (UK) standards — is on the
> M5b roadmap. File requests at
> <https://github.com/esploro-group/closegate/discussions>.

## When to fork this

✅ UK-incorporated single entity (or UK + Crown Dependencies)
✅ Revenue in GBP; some EUR / USD secondary
✅ Operating account at a UK clearing bank or Wise / Mercury UK
✅ Materiality in the £5,000–£25,000 range
✅ Audited or aspiring-to-audit under FRS 102 or IFRS

❌ US-incorporated parent — use [`saas-startup.md`](saas-startup.md)
❌ EU OSS-VAT seller — use the EU-saas starter once shipped (M5b)

## The policy

```yaml
# policy.yaml — for a UK B2B SaaS company
# Forked from documentation/policy-library/starter-policies/uk-saas.md
# Last reviewed: 2026-05-14 by Finance + External Audit

version: "1.0"

description: |
  UK SaaS Ltd close-week reconciliation policy. Reviewed by Finance +
  External Audit (RSM UK) on 2026-05-14. Materiality threshold is
  calibrated to ~1% of expected annual revenue and re-reviewed each
  fiscal year. Reporting framework: FRS 102.

reporting_framework: "FRS_102"   # alternatives: IFRS, FRS_101, FRS_105

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. VAT control account postings always require
  human review (HMRC penalty risk).

# £10k materiality. UK external-audit practice often dictates a lower
# benchmark than US peers at comparable scale; talk to your reporting
# accountant before raising this above £25k.
materiality_threshold_gbp: "10000"
base_currency: "GBP"

strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_gbp: "10000"

  - name: fuzzy_match
    auto_confirm: false
    notes: "Always requires human review."

  - name: multi_to_one
    auto_confirm: false
    notes: "Always requires human review."

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above £10,000."
  - "Segregation of duties: proposer ≠ confirmer at all times."
  - "VAT control account postings (typically 2200/2201) always require human review — HMRC penalties for misclassification can be material."
  - "Exceptions older than 5 BACS business days escalate to the financial controller."

account_sensitivity:
  "2200":
    reason: "VAT control — HMRC reporting risk"
    tier_override: T2
  "2201":
    reason: "VAT — sales / output VAT"
    tier_override: T2

entities:
  - entity_id: "uk-parent"
    name: "Your UK SaaS Ltd"
    timezone: "Europe/London"
    cutoff_time: "23:59"
    calendar: "UK_BACS"
    base_currency: "GBP"
    companies_house_number: "12345678"  # adopters fill in their own

aged_exception:
  threshold_business_days: 5
  calendar: "UK_BACS"
  on_aged: "escalate_to_financial_controller"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"
```

## Why these defaults

- **`UK_BACS` calendar** is what your bank uses for ACH-equivalent
  settlement (BACS Direct Credit / Direct Debit; three-day cycle:
  submission day, processing day, settlement day). The `holidays`
  Python library gives you England + Wales bank closures by default;
  see [reference: timezone & calendar](../../reference/timezone-and-calendar.md)
  for switching to Scotland or NI.
- **VAT tier-override** catches the common pattern where an LLM
  miscodes a reverse-charge EU service as standard-rated UK supply.
  HMRC penalties for filed VAT errors above £10,000 can reach 100% of
  the unpaid tax — well worth the HITL friction.
- **FRS 102 framing** is the right default for the typical UK SaaS Ltd
  pre-listing. If you're FRS 101 (qualifying parent / subsidiary
  electing for IFRS recognition + measurement), set
  `reporting_framework: "FRS_101"` and update sensitive accounts per
  your auditor's IFRS-specific risks.
- **£10k materiality** is the common starting point for an external
  audit conversation in the £1m–£10m turnover band. Your reporting
  accountant will pin a number; this is the placeholder.

## Compliance mapping

The US `COMPLIANCE.md` framework (SOC 2, NIST AI RMF, SOX 404, PCAOB)
maps to the UK as follows:

| US framing | UK framing |
|---|---|
| SOC 2 CC6.1 (logical access) | ISO 27001 A.9 |
| SOX 404 ICFR | ISA (UK) 315 + FRC 2024 audit-quality framework |
| PCAOB AS 1215 (audit documentation) | ISA (UK) 230 |
| SEC 17 CFR 240.17a-4 retention | UK Companies Act 2006 s.388 (6 years) |
| NIST AI RMF Agentic Profile | UK AI White Paper (cross-sector principles); ICO AI guidance |

The full UK control-mapping doc ships in M5b. Until then, your auditor
can read the [US `COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
and apply the table above.

_As-of: 2026-05_
