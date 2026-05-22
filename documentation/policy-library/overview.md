---
title: closegate policy library — starter policy.yaml files for common shapes
description: Fork-and-edit policy.yaml starter library covering SaaS startups, mid-market, fintech, multi-entity holdcos, public companies, and UK/EU/JP/IN locales. Cuts the policy authoring step from days to hours.
---

# Policy library

<div class="answer-box" markdown>
**Your `policy.yaml` is the contract between your finance team and the
gate** — and the artifact your external auditor reviews most carefully.
This page is a starter library of policies for common company shapes,
covering US SaaS startups, mid-market, fintech, multi-entity holdcos,
public companies on SOX, and UK / EU / JP / IN locale variants. Fork the
closest match and edit; don't author from scratch.
</div>

The full reference is in [policy.yaml reference](../reference/policy-yaml-reference.md).

## Pick the closest starter

| Starter | Best fit | Materiality | Key features |
|---|---|---|---|
| **SaaS startup** (`seeds/saas/matching_spec.json`) | YC + Series-A B2B SaaS, Stripe + Mercury, single US entity | $10,000 | Contractor account (5030) forced-human; deferred revenue (2310); ASC 606 patterns |
| **Mid-market** (`seeds/acme/matching_spec.json`) | Industry-neutral; vendor + bank-numbered counterparties | $10,000 | Intercompany accounts (1500/2500) forced-human; minimal narrative |
| **Multi-entity holdco** (`seeds/holdco/matching_spec.json`) | US-parent + UK + DE subs; multi-currency; intercompany | $10,000 per entity | Per-entity tz + calendar (US Federal / UK BACS / EU TARGET2); intercompany forced-human; reopen requires dual-human |
| **Fintech / payments** (`seeds/fintech/matching_spec.json`) | Payments processor, segregated customer funds | $10,000 | Customer funds account (1030) + Customer liabilities (2030) forced-human; FX settlement buffer (1040); higher fuzzy tolerance for FX skew |

These ship in the repo at `seeds/<pack>/matching_spec.json` (legacy
shape; M0.4 converges on YAML at `policy/policy.yaml`).

### M7 — 11 executable `policy.yaml` starters

Available at [`documentation/policy-library/starter-policies/yaml/`](starter-policies/) — fork
the closest match, validate with
`closegate-engine policy validate <path-to.yaml>`:

| YAML | Locale | Notes |
|---|---|---|
| `saas-startup.yaml` | US | Single-entity B2B SaaS |
| `acme-mid-market.yaml` | US | Generic mid-market |
| `fintech-payments.yaml` | US | Segregated customer funds |
| `multi-entity-holdco.yaml` | US + UK + DE | 3-entity holdco; intercompany |
| `public-company-sox.yaml` | US | SOX-flavored, public company |
| `uk-saas.yaml` | UK | GBP; BACS calendar |
| `eu-saas.yaml` | EU | EUR; TARGET2 calendar |
| `jp-saas.yaml` | JP | JPY; JP TSE calendar; 15:00 JST cutoff |
| `in-saas.yaml` | IN | INR; NSE/BSE calendar; 18:30 IST cutoff |
| `au-saas.yaml` | AU | AUD; ASX calendar (M7 — new) |
| `ca-saas.yaml` | CA | CAD; TSX calendar (M7 — new) |

## What to change first

Whichever starter you fork, change these four things before going live:

### 1. `materiality_threshold_usd`

The default ($10,000) is illustrative. Your reporting context determines
the right number. Common framings:

- **Pre-revenue / seed-stage:** smaller — $1,000 to $5,000 — so the
  gate fires often enough to catch real errors
- **Series A B2B SaaS** ($5M–$20M ARR): $5,000 to $25,000
- **Series B / public-company prep:** $25,000 to $100,000 — typically
  set in conversation with the external auditor
- **Public company:** computed annually as a fraction (e.g. 5%) of
  pre-tax income or revenue

Whatever you pick, **document the rationale in the policy file's
`description` field**. Auditors read it.

### 2. `account_sensitivity` map

Tag every account that touches:

- **Customer funds** (your "segregated" accounts) — force human review
- **Intercompany** (1500, 2500, or your equivalents) — force human review
- **Payroll clearing** — force human review (1099 reporting risk)
- **Tax payable / receivable** — force human review (state nexus risk)
- **Above-materiality monitored accounts** (cash, AR, AP for large vendors)

Each tagged account gets `tier_override: T2` so the gate routes any
match touching it to HITL regardless of amount.

### 3. `entities` list

Even single-entity companies declare an entity. Multi-entity companies
declare one per legal entity with the correct timezone + cutoff +
calendar. The `holdco` starter is the model.

### 4. `constraint_hard_rules` text

The verbatim rule text is what your auditor sees on every blocked event.
Edit these to use **your team's language** — accounts you own, vendors
you have, regulatory frameworks you cite. Plain English; no jargon.

## What not to change (until you really know why)

- **Default rounding mode** is `ROUND_HALF_EVEN`. GAAP-aligned. Change
  only with auditor sign-off.
- **Default approval-envelope timeout** is 5 business days. Aligned
  with aged-exception practice; change only with controller sign-off.
- **Tier definitions** (T0/T1/T2/T3 semantics). These are codified in
  `closegate_policy.tiers`. Override per-tier routing if needed; don't
  add a fifth tier.

## When to add fields

Add fields **after** you have a clear unmet need, not in anticipation.
The starter shape covers the universal cases; everything else is a
deliberate decision your team makes with their auditor.

Common additions:

- `tax_rounding_mode` (per-line vs invoice-total) — when your team
  files sales tax in ≥3 states
- `fx_rate_freshness_days` — when your team has multi-currency
  exposure and a stale-rate failure is a real risk
- `payment_run_cutoffs` — when you're getting to M3 AP automation
- `custom_calendar.<name>` — when you have a company-specific business
  calendar (factory close week, finance-team off-cycle, etc.)

## What this looks like in practice

A B2B SaaS Series A company's policy review typically takes:

- **Week 1:** controller forks `seeds/saas/matching_spec.json` to
  `policy.yaml`; replaces sample account codes with company's chart
- **Week 2:** finance + audit-committee review during a 60-min
  walkthrough; edits to `description` and `constraint_hard_rules` text
- **Week 3:** first shadow run; controller notes which rules fired
  too often or not often enough; iterates
- **Week 4:** final policy approved; `eval` regression-gated on
  changes

Total review effort: 4-6 hours of senior controller time + 1 hour of
auditor walkthrough. Not a multi-month implementation.

## Where to go next

- [policy.yaml reference](../reference/policy-yaml-reference.md) — every field, every value, every default
- [Starter: SaaS startup](starter-policies/saas-startup.md) — full annotated saas policy
- [Starter: fintech / payments](starter-policies/fintech-payments.md) — full annotated fintech policy
- [Starter: multi-entity holdco](starter-policies/multi-entity-holdco.md) — full annotated holdco policy
- [Concepts: the policy gate](../concepts/the-policy-gate.md) — what the gate does with this file
- [Concepts: FX rates](../concepts/fx-rates.md) — how `fx_rates:` and `CLOSEGATE_FX_ADAPTER` interact
- [Concepts: intercompany matching](../concepts/intercompany-matching.md) — how `intercompany_rules:` fires
