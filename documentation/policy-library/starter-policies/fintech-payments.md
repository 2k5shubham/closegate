---
title: Starter policy — fintech / payments processor
description: closegate starter policy.yaml for a US payments processor with segregated customer funds — USD base, $25K materiality, multi-currency FX buffer narrative.
---

# Starter policy: fintech / payments processor

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the fintech / payments
processor archetype.** It fits a US-incorporated payments processor
that holds customer funds in segregated accounts (a regulatory
requirement), earns from interchange + FX spread + subscription fees,
settles daily across card networks / bank rails, has multi-currency
exposure, and needs higher fuzzy-match tolerance for FX skew. Built
around the `seeds/fintech/` synthetic pack.
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/fintech-payments.yaml`](yaml/fintech-payments.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

## When to fork this

✅ You hold customer funds in segregated accounts (regulatory requirement)
✅ Revenue from interchange + FX spread + subscription fees
✅ Settle daily via card networks and/or bank rails
✅ Multi-currency exposure (USD primary, EUR/GBP secondary)
✅ Higher tolerance for fuzzy matches due to FX skew

❌ No customer-funds segregation → use `saas-startup.md` instead

## The policy

```yaml
# policy.yaml — for a fintech / payments processor
# Forked from documentation/policy-library/starter-policies/fintech-payments.md
# Last reviewed: 2026-05-14 by Finance + External Audit + Compliance

version: "1.0"

description: |
  Lumen Pay, Inc. (rename to yours) close-week reconciliation policy.
  Customer funds segregation is the dominant compliance driver; every
  account that touches segregated funds is forced_human.
  Reviewed by Finance + External Audit + Compliance on 2026-05-14.

override_policy: |
  Any match involving customer-funds segregation accounts (1030, 2030)
  ALWAYS requires human review regardless of amount or match type.
  Above-materiality engine-proposed matches require human approval.
  LLM-proposed matches always require human confirmation.

materiality_threshold_usd: "10000"

strategies:
  - name: exact_match
    description: |
      Same account_code, same currency, same amount, same reference.
      Tolerance: $0.00.
    auto_confirm: true
    auto_confirm_limit_usd: "10000"

  - name: fuzzy_match
    # Wider tolerance than SaaS — payments processors see real FX skew
    # and per-network fee differences.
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

# Aggressive sensitivity tagging — every customer-funds-adjacent account
# is forced_human.
account_sensitivity:
  "1030":
    reason: "Customer funds (settlement) — segregated; regulatory"
    tier_override: T2
  "2030":
    reason: "Customer liabilities — pair of 1030; segregated"
    tier_override: T2
  "1040":
    reason: "FX settlement buffer — cross-currency exposure"
    tier_override: T2
  "1110":
    reason: "Card network receivable — large positions; T+1 settlement"
    tier_override: T2
  "2050":
    reason: "Pending refunds — customer-impact risk"
    tier_override: T2

entities:
  - entity_id: lumen-us
    name: "Lumen Pay, Inc. (US)"   # ← rename to yours
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"

# Aged exceptions are higher-risk in fintech — escalate at 3 days, not 5.
aged_exception:
  threshold_business_days: 3
  calendar: "US_FEDERAL"
  on_aged: "escalate_to_manager"

approval_envelope:
  default_timeout_business_days: 3
  on_expire: "audit_and_close"

# FX rates from a daily feed adapter (M3). The fixed-rate below is the
# pilot-mode fallback.
fx_rates:
  EUR_USD: "1.10"
  GBP_USD: "1.28"
```

## Customer-funds segregation discipline

The single most important rule for a payments processor: **every
account that touches segregated customer funds must be tagged
`tier_override: T2`**. There is no acceptable level of automated
mutation on these accounts; the regulatory framework (state money-
transmitter licenses, BSA/AML obligations, MiCA in the EU) requires
human accountability for every movement.

closegate's policy gate refuses any non-human actor on T2 transitions.
The audit log records the verbatim rule text on every blocked event,
which is the artifact your regulator examines.

## FX skew vs precision

Fintech reconciliation sees more fuzzy-tolerance hits than SaaS because
of FX. closegate ships an extensible currency registry — if you need to
add stablecoin support (USDC, USDT) or non-fiat tokens, see
[currency-and-rounding](../../reference/currency-and-rounding.md).

The default fuzzy tolerance ($5 or 0.1%) is appropriate for USD/EUR
flows; for high-volume crypto or FX, tune the percentage:

```yaml
strategies:
  - name: fuzzy_match
    description: |
      Same account_code, same currency, same reference, amount within
      tolerance. Tolerance: $5.00 or 0.5%, whichever is greater.
```

## Where to go next

- [Currency and rounding](../../reference/currency-and-rounding.md) — multi-currency precision
- [Timezone and calendar](../../reference/timezone-and-calendar.md) — settlement cutoff timing
- [policy.yaml reference](../../reference/policy-yaml-reference.md) — every field documented

_As-of: 2026-05_
