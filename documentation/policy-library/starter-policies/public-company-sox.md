---
title: Starter policy — public-company SOX-heavy
description: closegate starter policy.yaml for a US-listed SOX 404 public company — USD, $5K tighter materiality, sox_404_dual_review constraint, broad SAB 99 tagging.
---

# Starter policy: public-company SOX-heavy

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the SOX-heavy public-company
archetype.** It fits a US-listed public company under SOX 404 with
Big-4 / PCAOB external audit, materiality computed as a fraction of
pre-tax income, quarterly disclosure-committee review of material
changes, and a documented ICFR framework that explicitly includes AI
controls. Stricter materiality, broader sensitivity tagging, mandatory
audit-committee approval on every policy change.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/public-company-sox.yaml`](yaml/public-company-sox.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Use this when your reporting is subject to PCAOB inspection + your
external auditor expects a defensible Internal Controls over Financial
Reporting (ICFR) framework around the AI-augmented close.

## When to fork this

✅ US-listed public company (NYSE, Nasdaq) under SOX 404
✅ External audit by Big-4 or PCAOB-registered firm
✅ Materiality computed annually as a fraction of pre-tax income
✅ Quarterly disclosure committee reviews material changes
✅ Documented ICFR including AI controls

❌ Pre-IPO with no SOX exposure → use [SaaS startup](saas-startup.md)
   or [Acme mid-market](acme-mid-market.md)
❌ Mid-market private → use [Acme mid-market](acme-mid-market.md)
❌ Multi-entity holdco → use [holdco](multi-entity-holdco.md) (and
   layer the SOX rules on top)

## The policy

```yaml
# policy.yaml — for a US-listed public company under SOX 404
# Forked from documentation/policy-library/starter-policies/public-company-sox.md
# Last reviewed: 2026-05-15 by Finance + External Audit + Audit Committee

version: "1.0"

description: |
  [COMPANY] reconciliation policy. Public-company SOX-404 compliant.
  Materiality calibrated annually per FASB / SEC guidance against
  pre-tax income. Every change to this file requires audit-committee
  pre-approval per the disclosure committee charter (see
  https://[your-internal-portal]/disclosure-committee).
  Reviewed: 2026-05-15.

override_policy: |
  No automated state changes are permitted on accounts material to
  financial statements without distinct-actor confirmation. LLM-proposed
  matches always require human confirmation. Above-materiality matches
  require both distinct-human approval AND non-empty rationale per the
  PCAOB guidance on AI-augmented audit evidence (see the audit
  committee charter sec 3.2).

# Materiality is computed annually as 5% of forecast pre-tax income.
# This value MUST be re-approved by the audit committee at the start
# of each fiscal year (FASB ASC Topic 105 + SEC SAB 99 framework).
materiality_threshold_usd: "500000"

strategies:
  - name: exact_match
    description: |
      Same account_code, same currency, same amount, same reference.
      Tolerance: $0.00.
    auto_confirm: true
    auto_confirm_limit_usd: "500000"

  - name: fuzzy_match
    description: |
      Same account_code, same currency, same reference, amount within
      tolerance. Tolerance: $5.00 or 0.1%, whichever is greater.
    auto_confirm: false
    notes: "Always requires human review per PCAOB AS 1215."

  - name: multi_to_one
    description: |
      Multiple SL entries sum to one GL entry (or vice versa) with
      matching account and reference prefix. Tolerance on sum: $1.00.
    auto_confirm: false
    notes: "Always requires human review per PCAOB AS 1215."

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above $500,000, regardless of match type or confidence."
  - "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it. SOX 404 ICFR control SoD-001."
  - "Matches involving accounts identified as material under SAB 99 (see account_sensitivity below) always require human review regardless of amount."
  - "All exceptions older than 3 business days must be flagged for escalation to the finance controller. Material exceptions older than 5 business days must be reported to the disclosure committee."
  - "Reopening a closed period requires two distinct human approvers (group controller + audit lead) per the disclosure committee charter."
  - "Every policy.yaml change requires audit-committee pre-approval per the disclosure committee charter sec 4.1."

# Aggressive sensitivity tagging — every account material to the
# financial statements per SAB 99 must be forced-human.
account_sensitivity:
  "1010":
    reason: "Cash — primary operating account; material to financial position"
    tier_override: T2
  "1100":
    reason: "Accounts Receivable — material to revenue recognition"
    tier_override: T2
  "1500":
    reason: "Intercompany — material to consolidation; eliminations critical"
    tier_override: T2
  "2000":
    reason: "Accounts Payable — material to operating expenses"
    tier_override: T2
  "2300":
    reason: "Deferred Revenue — material to revenue recognition (ASC 606)"
    tier_override: T2
  "2500":
    reason: "Intercompany Payable — material to consolidation"
    tier_override: T2
  "3000":
    reason: "Common Stock — material to equity; SEC-disclosure-relevant"
    tier_override: T2
  "4000":
    reason: "Revenue — primary financial-statement metric"
    tier_override: T2

# Tier routing: T3 dual-human on closed-period reopen is NON-NEGOTIABLE
# per audit committee charter.
tier_routes:
  T3:
    require_distinct_humans: 2
    require_audit_evidence: true
    require_disclosure_committee_notification: true   # custom field; your impl

# Aged exceptions are higher-risk for public companies — escalate at 3 days,
# not 5, per the audit committee's quarterly disclosure committee charter.
aged_exception:
  threshold_business_days: 3
  calendar: "US_FEDERAL"
  on_aged: "escalate_to_disclosure_committee"

approval_envelope:
  default_timeout_business_days: 3
  on_expire: "audit_and_close_with_disclosure_committee_notification"

# Single US-parent entity, but public companies typically have subs;
# extend to multi-entity using the holdco starter as a base.
entities:
  - entity_id: parent
    name: "[COMPANY], Inc."
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"
```

## What changes vs the SaaS / mid-market starters

| Dimension | SaaS startup | Mid-market | Public company |
|---|---|---|---|
| Materiality basis | ~1% ARR | ~0.1% revenue | 5% pre-tax income (annual) |
| Materiality value | $10k | $50k | $500k+ |
| Aged-exception threshold | 5 business days | 5 business days | **3 business days** |
| Forced-human accounts | 1-2 (contractor) | 3-4 (intercompany + payroll) | **8+ (every material account)** |
| Policy change process | Controller PR review | Finance committee | **Audit committee pre-approval** |
| Reopen-closed-period | T3 dual-human | T3 dual-human | **T3 + disclosure-committee notification** |

The public-company starter is **deliberately conservative**. PCAOB
inspection criticism is asymmetric — being too cautious is a
non-event; being too permissive is a multi-quarter remediation. The
controls layer should be tighter than your team thinks they need.

## Pre-deployment checklist (public-company specific)

- [ ] Audit committee resolution authorizing closegate adoption
- [ ] Disclosure committee charter updated to reference closegate
      controls + the Form 10-K disclosure requirement for material
      AI-augmented controls
- [ ] External auditor walkthrough completed (per
      [audit evidence package](../../for-auditors/audit-evidence-package.md))
- [ ] AI risk register entry approved by audit committee
- [ ] CISO sign-off on the [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md) threat model
- [ ] Backup pipeline writes to immutable cold storage with 7-year
      retention (SEC 17 CFR 240.17a-4)
- [ ] Eval harness scheduled nightly + alerts to the on-call rotation
- [ ] Tabletop exercise of the [incident playbook](../../operations/incident-playbook.md)
      with audit + legal observers

## Quarterly review cadence

Public-company adopters should review:

- **Quarterly** — eval-harness pass rates against the prior quarter;
  any policy violations surfaced; any audit log integrity failures
- **Annually at fiscal year start** — re-calibrate materiality;
  re-confirm sensitive-account list against SAB 99 changes; refresh AI
  risk register entry
- **At each disclosure-committee meeting** — review pending T3 actions
  + any reopen-closed-period requests

## Where to go next

- [policy.yaml reference](../../reference/policy-yaml-reference.md) — every field documented
- [SOC 2 readiness](../../about/soc2-readiness.md) — adjacent compliance posture
- [COMPLIANCE.md](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md#sox-404--internal-controls-over-financial-reporting-us-public-companies) — full SOX 404 mapping
- [For auditors: control mapping](../../for-auditors/control-mapping-detailed.md)

_As-of: 2026-05_
