---
title: Starter policy — Acme Corp (mid-market)
description: closegate starter policy.yaml for a US mid-market single-entity company (industry-neutral) — USD, $10K materiality, intercompany 1500/2500 tier_override=T2.
---

# Starter policy: Acme Corp (mid-market)

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the Acme mid-market
archetype.** It fits an industry-neutral mid-market US company
(~$25M-$200M revenue, distribution / manufacturing /
professional-services / non-profit), single legal entity in USD, with
a large anonymized vendor pool. Built around the `seeds/acme/`
synthetic pack so internal-IT review gets a "boring" unopinionated
baseline before tuning.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/acme-mid-market.yaml`](yaml/acme-mid-market.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

Use this when you want closegate's defaults to look unopinionated +
your internal-IT review needs a "boring" baseline before tuning.

## When to fork this

✅ Mid-market US (~$25M-$200M revenue), non-tech-forward industry
✅ Distribution / manufacturing / professional-services / non-profit
✅ Single legal entity, USD reporting only
✅ Large vendor pool (hundreds), all anonymized in your AP system
✅ Higher materiality threshold than SaaS startups

❌ B2B SaaS Series A → use [SaaS startup](saas-startup.md) instead
❌ Multi-entity → use [holdco](multi-entity-holdco.md)
❌ Regulated payments → use [fintech](fintech-payments.md)

## The policy

```yaml
# policy.yaml — for an industry-neutral mid-market US company
# Forked from documentation/policy-library/starter-policies/acme-mid-market.md
# Last reviewed: 2026-05-15 by Finance + External Audit

version: "1.0"

description: |
  Acme Corp (rename to yours) close-week reconciliation policy.
  Mid-market US single-entity, USD-only reporting. Materiality threshold
  calibrated to ~0.1% of expected annual revenue ($50M ARR → $50k).
  Reviewed by Finance + External Audit on 2026-05-15.

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. Matches involving forced_human accounts
  always require human review.

# 0.1% of ARR is the standard mid-market starting point.
# Public-company prep should re-calibrate per audit-committee guidance.
materiality_threshold_usd: "50000"

strategies:
  - name: exact_match
    description: |
      Same account_code, same currency, same amount, same reference.
      Tolerance: $0.00.
    auto_confirm: true
    auto_confirm_limit_usd: "50000"

  - name: fuzzy_match
    description: |
      Same account_code, same currency, same reference, amount within
      tolerance. Tolerance: $5.00 or 0.1%, whichever is greater.
    auto_confirm: false
    notes: "Always requires human review."

  - name: multi_to_one
    description: |
      Multiple SL entries sum to one GL entry (or vice versa) with
      matching account and reference prefix. Tolerance on sum: $1.00.
    auto_confirm: false
    notes: "Always requires human review."

constraint_hard_rules:
  - "Auto-confirm is NEVER permitted for matches above $50,000, regardless of match type or confidence."
  - "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it."
  - "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements."
  - "All exceptions older than 5 business days must be flagged for escalation to the finance controller."

# Sensitivity: tag intercompany + payroll-clearing accounts as forced-human.
# Mid-market companies typically don't have the segregated-customer-funds
# pattern (that's fintech) so the 1030 rule above is illustrative; rename
# to your actual sensitive account.
account_sensitivity:
  "1500":
    reason: "Intercompany receivable — material to consolidation"
    tier_override: T2
  "2500":
    reason: "Intercompany payable — material to consolidation"
    tier_override: T2
  "1130":
    reason: "Payroll clearing — 1099/W-2 reporting risk"
    tier_override: T2

# Single US entity, conservative defaults
entities:
  - entity_id: acme-corp
    name: "Acme Corp"   # ← rename to yours
    timezone: "America/Chicago"   # most mid-market is Central; adjust if you're not
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"

aged_exception:
  threshold_business_days: 5
  calendar: "US_FEDERAL"
  on_aged: "escalate_to_manager"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"
```

## What to customize before going live

1. **`materiality_threshold_usd`** — calibrate to ~0.1% of your expected
   annual revenue. A $50M company starts at $50k; adjust per audit-
   committee guidance.
2. **`account_sensitivity`** — replace the example codes with your
   actual sensitive accounts. Common ones for mid-market:
   - Intercompany (if multi-entity, you should be on holdco starter)
   - Payroll clearing (1099/W-2 reporting risk)
   - Tax payable / receivable (state nexus)
3. **`entities[0]`** — rename to your company; set the right timezone
   for your headquarters.
4. **`constraint_hard_rules`** — edit the verbatim text to use your
   team's language.

## Why mid-market is different from SaaS startup

| Dimension | Mid-market | SaaS startup |
|---|---|---|
| Materiality | ~0.1% of revenue | ~1% of ARR |
| Vendor pool | Hundreds, varied | Dozens, mostly cloud infra |
| Audit posture | Often pre-IPO; auditor-driven controls | Pre-Series-B; lighter touch |
| Sensitive accounts | Intercompany, payroll, tax | Contractor fees, customer funds |
| FX exposure | Low (USD-dominant) | Medium (Stripe-international) |

The defaults above reflect these differences — wider materiality, less
forced-human tagging, no FX rate config (skipped — single-currency).

## Where to go next

- [policy.yaml reference](../../reference/policy-yaml-reference.md) — every field documented
- [SaaS startup starter](saas-startup.md) — for tech-forward smaller teams
- [Multi-entity holdco starter](multi-entity-holdco.md) — when you scale to multiple entities
- [Public company SOX-heavy starter](public-company-sox.md) — when you go public
- [Materiality](../../concepts/materiality.md) — calibration framing

_As-of: 2026-05_
