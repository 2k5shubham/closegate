---
title: Starter policy — B2B SaaS startup
description: closegate starter policy.yaml for a US-incorporated B2B SaaS startup (seed → Series B) — single entity, USD, $10K materiality, Stripe + Mercury narrative.
---

# Starter policy: B2B SaaS startup

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the B2B SaaS startup
archetype.** It fits a US-incorporated B2B SaaS company between seed
and Series B (single US legal entity, USD reporting, Stripe revenue,
Mercury / Brex operating cash, AWS / Datadog / GitHub infra spend,
Gusto or Rippling payroll, materiality in the $5K–$25K range). Built
around the `seeds/saas/` synthetic pack — this file is literal, copy
it and replace your account codes / vendors.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/saas-startup.yaml`](yaml/saas-startup.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

This file is **literal** — copy it, replace the account codes / vendor
names with yours, and have your controller + auditor sign off as
described in [the policy library overview](../overview.md).

## When to fork this

✅ Single US legal entity (or multi-entity with US-USD reporting)
✅ Revenue collected via Stripe (or similar)
✅ Operating account at Mercury / Brex / Silicon Valley Bank successor
✅ Cloud infra spend on AWS / Datadog / GitHub / similar
✅ Contractors paid via Gusto, Rippling, or direct ACH
✅ Materiality threshold in the $5,000–$25,000 range

❌ Multi-entity holdco — use `holdco.md` instead
❌ Payments processor with segregated customer funds — use `fintech.md`
❌ Public company — your auditor will dictate specifics

## The policy

```yaml
# policy.yaml — for a B2B SaaS, Series A
# Forked from documentation/policy-library/starter-policies/saas-startup.md
# Last reviewed: 2026-05-14 by Finance + External Audit

version: "1.0"

description: |
  Northwind Software, Inc. (rename to yours) close-week reconciliation
  policy. Reviewed by Finance + External Audit on 2026-05-14.
  Materiality threshold is calibrated to ~1% of expected annual revenue;
  this should be re-reviewed at the start of each fiscal year.

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. Matches involving forced_human accounts
  always require human review.

# 1% of $1M ARR = $10k. Adjust to your scale; document the rationale.
materiality_threshold_usd: "10000"

strategies:
  - name: exact_match
    description: |
      Same account_code, same currency, same amount, same reference.
      Tolerance: $0.00.
    auto_confirm: true
    auto_confirm_limit_usd: "10000"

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
  - "Auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence."
  - "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it."
  - "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements."
  - "All exceptions older than 5 business days must be flagged for escalation to the finance controller."

# Sensitivity tier overrides per account. Tag anything that:
#   - touches customer funds
#   - touches intercompany
#   - is a 1099 reporting risk (contractor accounts)
#   - is your tax payable / receivable
account_sensitivity:
  "5030":
    reason: "Contractor fees — 1099 reporting + bank-change attack surface"
    tier_override: T2
  "1110":
    reason: "Stripe receivable — settles via card networks; needs human review on cutoff windows"
    tier_override: T2

# Single US entity. If/when you stand up a UK or EU sub, copy the holdco starter.
entities:
  - entity_id: us-parent
    name: "Northwind Software, Inc."   # ← rename to yours
    timezone: "America/New_York"        # or America/Los_Angeles, America/Chicago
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

1. **`description`** — replace company name + review date
2. **`materiality_threshold_usd`** — calibrate to ~1% of expected ARR
3. **`account_sensitivity`** — add your contractor account code, your
   Stripe receivable code, any account where ≥3-figure errors would be
   material
4. **`entities`** — replace company name + timezone
5. **`constraint_hard_rules`** — verbatim rule text shows up in the
   audit log; edit to use your team's language

## Tuning notes from the saas synthetic pack

The eval results on `seeds/saas/` give you a rough sense of what to
expect on real data:

- ~62% of GL entries auto-confirm via exact match (below materiality)
- ~18% surface as fuzzy proposals (controller reviews 25-50/period)
- ~8% are multi-to-one batches (Stripe payouts, batch transfers)
- ~10% are exceptions (need investigation)
- ~2% are seeded anomalies the gate catches

If your team is seeing 60-70% auto-confirm and a manageable inbox of
fuzzy proposals, the policy is well-calibrated. If everything is
escalating, your materiality threshold is too low or your fuzzy
tolerance is too tight.

## Where to go next

- [policy.yaml reference](../../reference/policy-yaml-reference.md) — every field documented
- [The policy gate](../../concepts/the-policy-gate.md) — how the gate uses these fields
- [30/60/90 pilot plan](../../adoption/30-60-90-pilot-plan.md) — how to deploy this policy

_As-of: 2026-05_
