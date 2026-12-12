---
title: Starter policy — EU B2B SaaS
description: closegate starter policy.yaml for an EU-incorporated B2B SaaS (DE GmbH default) — EUR base, EU_TARGET2, IFRS, €9K materiality, GDPR Art. 22 HITL framing.
---

# Starter policy: EU B2B SaaS

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the EU B2B SaaS archetype.**
It fits an EU-incorporated B2B SaaS company (default framing: a German
GmbH or Irish Ltd) that needs EUR base currency, `EU_TARGET2`
settlement, per-country civil calendars, IFRS-for-SMEs / HGB
reporting, OSS one-stop-shop VAT handling, and GDPR Article 22
auditable HITL on automated decisions producing legal effects.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/eu-saas.yaml`](yaml/eu-saas.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Diverges from
the [US SaaS starter](saas-startup.md) on:

- **Currency.** EUR base; USD / GBP secondary.
- **Calendar.** `EU_TARGET2` for cash settlement (Sat/Sun + Good Fri,
  Easter Mon, 1 May, 25/26 Dec closed); per-country civil calendar for
  sub-ledger close (German bank holidays differ from French; the
  `holidays` library covers both).
- **Reporting framework.** Defaults to **IFRS for SMEs** in countries
  that adopted it; **HGB** if you're a German GmbH below the size
  thresholds; **IFRS** (full) if listed.
- **VAT.** Sensitive-account tier on VAT control + the OSS one-stop-shop
  account (relevant for cross-border B2C — different return cycle than
  domestic VAT).
- **GDPR Article 22.** Auditable HITL for "decisions producing legal
  effects" — closegate's reasoning-replay primitive is designed for
  this.

> **Status: scaffold (M5b alpha).** Full per-country starter packs
> (`de-saas.md`, `fr-saas.md`, `ie-saas.md`, `nl-saas.md`) are on the
> M5b roadmap. File requests at
> <https://github.com/esploro-group/closegate/discussions>.

## When to fork this

✅ Single EU entity (DE / FR / IE / NL / ES / IT)
✅ Revenue in EUR; some USD secondary
✅ Operating account at an SEPA bank
✅ Materiality in the €5,000–€25,000 range
✅ Cross-border EU B2B (reverse-charge VAT) and / or EU B2C (OSS)

❌ US parent — use [`saas-startup.md`](saas-startup.md)
❌ UK entity — use [`uk-saas.md`](uk-saas.md)
❌ Listed equity — IFRS-full + your auditor will dictate

## The policy

```yaml
# policy.yaml — for an EU B2B SaaS company (default framing: German GmbH)
# Forked from documentation/policy-library/starter-policies/eu-saas.md
# Last reviewed: 2026-05-14 by Finance + External Audit

version: "1.0"

description: |
  Your EU SaaS GmbH close-week reconciliation policy. Reviewed by
  Finance + External Audit on 2026-05-14. Materiality is calibrated to
  ~1% of expected annual revenue. Reporting framework: IFRS for SMEs
  (switch to HGB if size thresholds permit; full IFRS if listed).

reporting_framework: "IFRS_SME"   # alternatives: HGB, IFRS, FR_PCG

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. VAT-control + OSS account postings always
  require human review. Decisions producing legal effects under GDPR
  Art. 22 (e.g. denying a refund, blocking a payment) require human
  review and reasoning-replay artifacts.

materiality_threshold_eur: "10000"
base_currency: "EUR"

strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_eur: "10000"

  - name: fuzzy_match
    auto_confirm: false

  - name: multi_to_one
    auto_confirm: false

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above €10,000."
  - "Segregation of duties: proposer ≠ confirmer at all times."
  - "VAT control account postings always require human review."
  - "OSS one-stop-shop postings always require human review (different filing cycle from domestic VAT)."
  - "Exceptions older than 5 TARGET2 business days escalate to the financial controller."

account_sensitivity:
  "1776":   # Umsatzsteuer 19% (SKR03) — adapt to your COA
    reason: "VAT control — output VAT 19%"
    tier_override: T2
  "1771":
    reason: "VAT control — output VAT 7%"
    tier_override: T2
  "OSS-CONTROL":
    reason: "OSS one-stop-shop — quarterly cross-border filings"
    tier_override: T2

entities:
  - entity_id: "de-parent"
    name: "Your EU SaaS GmbH"
    timezone: "Europe/Berlin"
    cutoff_time: "23:59"
    calendar: "EU_TARGET2"          # cash close
    civil_calendar: "DE_BANK"       # sub-ledger close
    base_currency: "EUR"
    handelsregister_number: "HRB 12345"  # adopters fill in their own

aged_exception:
  threshold_business_days: 5
  calendar: "EU_TARGET2"
  on_aged: "escalate_to_financial_controller"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"
```

## Why these defaults

- **`EU_TARGET2` for cash close** is what your SEPA bank uses for cross-
  border settlement: closed weekends + Good Friday, Easter Monday, 1 May,
  Christmas Day, Boxing Day. Domestic transfers within a single country
  follow the country civil calendar (`DE_BANK`, `FR_BANK` etc.), which
  is why we surface both as separate fields.
- **OSS one-stop-shop sensitivity** matters because OSS filings happen
  quarterly to a single member state for B2C cross-border sales — a
  miscoded transaction can cause a multi-country reconciliation
  headache. Forcing HITL is cheap insurance.
- **GDPR Art. 22 mention in the override policy** is the closegate
  pattern for "human review of automated individual decisions." The
  reasoning-replay primitive (see
  [concepts/reasoning-replay.md](../../concepts/reasoning-replay.md))
  is the artifact a DPO can show to a supervisory authority.

## Compliance mapping

| US framing | EU framing |
|---|---|
| SOC 2 CC6.1 | ISO 27001 A.9 + EU NIS2 (where applicable) |
| SOX 404 ICFR | local ICFR equivalent (DE: KonTraG / IDW PS 261 n.F.; FR: LSF) |
| PCAOB AS 1215 | ISA 230 (IAASB; transposed via national audit law) |
| SEC 17 CFR 240.17a-4 retention | local commercial code (DE HGB §257: 10 years; FR Code de Commerce L123-22: 10 years) |
| NIST AI RMF Agentic Profile | EU AI Act (high-risk classification for credit scoring; finance close is generally below the threshold but worth a DPIA) |

The full per-country control-mapping docs ship in M5b. Until then, your
DPO + statutory auditor can read the
[US `COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md)
and apply the table above.

_As-of: 2026-05_
