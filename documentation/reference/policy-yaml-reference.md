---
title: closegate policy.yaml reference — every field documented
description: Full reference for closegate's policy.yaml — the single source of truth for tier routing, materiality, sensitivity, and override text that the policy gate reads at load time.
---

# policy.yaml reference

<div class="answer-box" markdown>
**`policy.yaml` is meant to be the single source of truth for your finance team's policy in closegate.** Today the engine does not load it: the gate takes its threshold and sensitive accounts from `matching_spec.json` (see the status note below and [#20](https://github.com/esploro-group/closegate/issues/20)). Nothing else mutates it. Changes are PR-reviewed by your team — that is the audit trail. The file declares version, description, verbatim override text, materiality thresholds, sensitivity tags, and tier routing rules — every field is enumerated below with an annotated full example.
</div>

> **Status note.** The M0 reference workflow uses
> `seed/matching_spec.json` (legacy shape) which closegate parses into
> the same internal model. The forward shape — and the one this page
> documents — is YAML, named `policy.yaml`. The engine does not read
> `policy.yaml` yet, so editing it does not change what the gate
> enforces; [#20](https://github.com/esploro-group/closegate/issues/20) tracks the fix.

## Full annotated example

```yaml
# policy.yaml — closegate policy contract
version: "1.0"

# Free-text description. Surfaced in audit/UI; auditors read it.
description: |
  Northwind Software, Inc. — close-week reconciliation policy.
  Reviewed by Finance + External Audit on 2026-03-15.

# Verbatim override text. Always quoted by the gate on policy_violation
# events. Keep this in plain English a non-technical reader understands.
override_policy: |
  Any LLM-proposed match requires human confirmation regardless of
  amount. Engine-proposed matches above the materiality threshold
  require human approval. Matches involving forced_human accounts
  always require human review.

# Materiality threshold for auto-confirm. Above this, an engine actor's
# confirm routes to RequireHumanApproval.
materiality_threshold_usd: "10000"

# Strategies the matcher pipeline runs, in priority order.
# (See concepts/the-policy-gate.md for the runtime semantics.)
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

  - name: multi_to_one
    description: |
      Multiple SL entries sum to one GL entry (or vice versa) with
      matching account and reference prefix. Tolerance on sum: $1.00.
    auto_confirm: false

# Hard rules — verbatim, parsed into structured invariants by the gate.
constraint_hard_rules:
  - "Matches involving the Customer Funds account (1030) always require human review due to regulatory segregation requirements."
  - "All exceptions older than 5 business days must be flagged for escalation to the finance controller."

# Account sensitivity — tier overrides per account. (M0.4 native field;
# legacy: derived from constraint_hard_rules via text parser.)
account_sensitivity:
  "1030":
    reason: "Customer funds — regulatory segregation"
    tier_override: T2
  "5030":
    reason: "Contractor fees — 1099 reporting + bank-change attack surface"
    tier_override: T2

# Tier routing — override defaults per tier. Most teams leave this alone.
tier_routes:
  T2:
    require_actor_kinds: [human]
    require_distinct_proposer_confirmer: true
    max_age_business_days: 5
  T3:
    require_distinct_humans: 2
    require_audit_evidence: true

# FX rates. Production deployments inject these from a daily feed
# adapter (M3); demo deployments hard-code.
fx_rates:
  EUR_USD: "1.10"
  GBP_USD: "1.28"

# Per-entity timezone + cutoff + calendar policy.
entities:
  - entity_id: us-parent
    name: "Northwind Software, Inc."
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "US_FEDERAL"
    base_currency: "USD"

# Aged-exception escalation policy.
aged_exception:
  threshold_business_days: 5
  calendar: "US_FEDERAL"
  on_aged: "escalate_to_manager"

# Approval envelope timeout — how long a PENDING envelope sits before
# the sweeper transitions it to EXPIRED.
approval_envelope:
  default_timeout_business_days: 5
  on_expire: "audit_and_close"
```

## Required fields

These must be present or the engine refuses to start:

- `version`
- `description`
- `override_policy`
- `materiality_threshold_usd`
- `strategies` (must include `exact_match`)
- `constraint_hard_rules` (at least one rule)

## Optional fields

Default behaviors are sensible if you omit:

- `account_sensitivity` — defaults to empty (no tier overrides)
- `tier_routes` — defaults match the `closegate_policy.tiers.Tier`
  predicates
- `fx_rates` — defaults via `CLOSEGATE_FIXED_FX_*` env vars
- `entities` — defaults to a single `default` entity with UTC + 23:59
  cutoff + `US_FEDERAL` calendar
- `aged_exception` — defaults to 5 business days
- `approval_envelope` — defaults to 5 business days

## What the gate does with this

| Field | Where read | What it enforces |
|---|---|---|
| `materiality_threshold_usd` | `policy.gate(action=CONFIRM, ...)` materiality branch | Above-threshold engine confirms route to HITL |
| `override_policy` (text) | `policy_clauses.build_policy_clauses(spec)` | Quoted verbatim on every policy_violation event |
| `constraint_hard_rules` (text) | `policy_clauses.build_policy_clauses(spec)` + parsers | Specific clauses (account-forced-human, aged-exception) extracted from rule text |
| `account_sensitivity.{code}.tier_override` | Gate's account-sensitivity check | Forces any match touching this account to the specified tier |
| `tier_routes.T2.require_actor_kinds` | Gate's tier-routing | Refuses non-matching actor kinds |
| `entities.[*].cutoff_time` + `timezone` | Period close FSM + dashboard | Defines period boundaries; overlap detection |
| `aged_exception.threshold_business_days` | Exception lifecycle sweeper | Escalates aged exceptions to manager |

## Validation

The CLI validates a policy file on load:

```sh
closegate-engine policy --validate path/to/policy.yaml
```

Output:

```
✓ version present (1.0)
✓ materiality_threshold_usd parseable as Decimal
✓ 3 strategies declared; exact_match present
✓ 2 constraint_hard_rules; 1 account-forced-human, 1 aged-exception parsed
✓ entities: 1 declared; timezone+calendar valid
✓ tier_routes consistent with Tier enum
```

Any failure refuses startup. The system never silently enforces a policy
it cannot fully interpret.

## Change management

Recommended workflow for production deployments:

1. Policy lives in a git repo (the same one as your closegate
   deployment, or a separate finance-policies repo).
2. PRs to `policy.yaml` go through audit-committee review (or the
   delegated equivalent).
3. `make eval` runs against the new policy on the PR; regressions fail
   the merge check.
4. On merge, the deployment reloads the file; the audit log records
   `POLICY_RELOADED` with the new file's SHA.

This is the canonical way to keep your auditor happy: policy changes
have the same change-management discipline as code.

## Where to go next

- [The policy gate](../concepts/the-policy-gate.md) — how the gate uses these fields
- [Currency and rounding](currency-and-rounding.md) — what units the gate works in
- [Timezone and calendar](timezone-and-calendar.md) — what the entity fields mean
- [Policy library](../policy-library/overview.md) — starter `policy.yaml`s for common company shapes
