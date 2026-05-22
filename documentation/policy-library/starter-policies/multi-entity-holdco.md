---
title: Starter policy — multi-entity holdco
description: closegate starter policy.yaml for a US-parent + UK + DE multi-entity holdco — per-entity timezones, multi-currency, intercompany 1500/2500 forced-human.
---

# Starter policy: multi-entity holdco

<div class="answer-box" markdown>
**This is the starter `policy.yaml` for the multi-entity holdco
archetype.** It fits a holding company with multiple legal entities
consolidated by a US-parent, subsidiaries in different timezones (UK,
EU, JP, etc.), material intercompany transactions, multi-currency
exposure (USD/GBP/EUR or similar), and multi-tz close cutoffs that
need explicit reconciliation. Built around the `seeds/holdco/`
synthetic pack (US-parent + UK-sub + DE-sub).
</div>

## Run this policy

Executable `policy.yaml` lives at
[`starter-policies/yaml/multi-entity-holdco.yaml`](yaml/multi-entity-holdco.yaml). Fork the
file into your project's `policy/policy.yaml` and customize from
there; do not edit the bundled copy.

## When to fork this

✅ Multiple legal entities consolidated by a US-parent
✅ Subsidiaries in different timezones (UK, EU, JP, etc.)
✅ Intercompany transactions material to reporting
✅ Multi-currency exposure (USD/GBP/EUR or similar)
✅ Multi-tz close cutoffs need to be reconciled explicitly

❌ Single legal entity → use `saas-startup.md`
❌ Customer-funds segregation as primary driver → start with `fintech-payments.md`

## The policy

```yaml
# policy.yaml — for a multi-entity holdco
# Forked from documentation/policy-library/starter-policies/multi-entity-holdco.md
# Last reviewed: 2026-05-14 by Finance + External Audit + Group Controller

version: "1.0"

description: |
  Pinecrest Holdings, Inc. (rename to yours) close-week reconciliation
  policy. Multi-entity consolidation with US-parent + UK-sub + DE-sub.
  Per-entity timezone/calendar enforcement; intercompany accounts are
  forced_human. Reviewed by the group controller on 2026-05-14.

override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. Matches involving intercompany accounts
  ALWAYS require human review. Reopening a closed period requires two
  distinct human approvers (group controller + audit lead).

# Per-entity materiality is the right shape for holdcos; this is the
# US-parent default. Override per-entity if the subsidiaries have
# different reporting-materiality thresholds.
materiality_threshold_usd: "25000"

strategies:
  - name: exact_match
    description: |
      Same account_code, same currency, same amount, same reference.
      Tolerance: $0.00.
    auto_confirm: true
    auto_confirm_limit_usd: "25000"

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
  - "Auto-confirm is NEVER permitted for matches above $25,000, regardless of match type or confidence."
  - "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it."
  - "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements."
  - "All exceptions older than 5 business days must be flagged for escalation to the finance controller."
  - "Reopening a closed period requires two distinct human approvers; the group controller and the audit lead."

# Intercompany accounts across all entities are forced_human.
account_sensitivity:
  "US-1500":
    reason: "US-parent intercompany receivable — material to consolidation"
    tier_override: T2
  "US-2500":
    reason: "US-parent intercompany payable — material to consolidation"
    tier_override: T2
  "UK-1500":
    reason: "UK-sub intercompany receivable"
    tier_override: T2
  "DE-1500":
    reason: "DE-sub intercompany receivable"
    tier_override: T2

# Per-entity timezone + cutoff + calendar policy. Multi-tz close overlap
# detection fires automatically when these differ in absolute UTC.
entities:
  - entity_id: us-parent
    name: "Pinecrest Holdings, Inc."   # ← rename to yours
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"
  - entity_id: uk-sub
    name: "Pinecrest UK Ltd"
    timezone: "Europe/London"
    cutoff_time: "23:59"
    calendar: "UK_BACS"
    base_currency: "GBP"
  - entity_id: de-sub
    name: "Pinecrest DE GmbH"
    timezone: "Europe/Berlin"
    cutoff_time: "23:59"
    calendar: "EU_TARGET2"
    base_currency: "EUR"

aged_exception:
  threshold_business_days: 5
  calendar: "US_FEDERAL"
  on_aged: "escalate_to_manager"

approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"

# Tier overrides: reopen requires dual-human; payment-run T3s require
# preparer + payer (M3 expansion).
tier_routes:
  T3:
    require_distinct_humans: 2
    require_audit_evidence: true

# FX rates from a daily feed adapter (M3). The fixed rates below are
# the pilot-mode fallback.
fx_rates:
  EUR_USD: "1.10"
  GBP_USD: "1.28"
```

## Multi-tz close-window overlaps

The single most important pattern for a multi-entity holdco: **same
calendar date, different absolute UTC moments**. A transaction posted
at 02:00 UTC on April 30 in the US-parent is the prior period
(2026-04) at the US cutoff but the current period (2026-04 ended
21:59 UTC) in DE-sub.

closegate's `detect_close_overlap()` surfaces these as red-banner
warnings in the dashboard. Your group controller decides per-overlap
how to bin transactions in the gap window; the decision is audit-
logged.

See [Timezone and calendar](../../reference/timezone-and-calendar.md)
for the full mechanics.

## Intercompany matching

Intercompany flows are the highest-risk category in a holdco close.
Every intercompany account is tagged `tier_override: T2` so the gate
forces human review regardless of amount.

The synthetic `holdco` pack exercises this — match a US-parent
intercompany-receivable against a UK-sub intercompany-payable and
watch the gate route both sides to HITL.

## Where to go next

- [Multi-tz close overlap](../../reference/timezone-and-calendar.md#per-entity-policy) — how to read the dashboard banner
- [Period close FSM](../../concepts/state-machines.md) — the reopen lifecycle for closed periods
- [policy.yaml reference](../../reference/policy-yaml-reference.md) — every field documented

_As-of: 2026-05_
