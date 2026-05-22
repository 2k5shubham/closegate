---
title: Materiality in closegate — a single auditable threshold
description: How closegate models materiality as a single configurable number — materiality_threshold_usd — that drives tier escalation for engine-side auto-confirms, deliberately auditable and reviewable.
---

# Materiality

<div class="answer-box" markdown>
**Materiality is the second-most-cited control after SoD**, and closegate models it as a single number — `materiality_threshold_usd` — that drives tier escalation for engine-side auto-confirms. Engine-proposed matches above the threshold escalate to HITL, full stop. The single-number design is deliberate: it is auditable (one value in `policy.yaml`), reviewable (PR-gated), and comparable across teams, vendors, and audit cycles.
</div>

## The rule

> Engine-proposed matches above the materiality threshold escalate to HITL.

In code:

```python
if actor.kind == ActorKind.ENGINE and match.amount_usd > self.cap:
    return RequireHumanApproval(
        self._clause(PolicyReason.MATERIALITY_OVER_THRESHOLD)
    )
```

The check applies specifically to engine actors auto-confirming — the LLM
and humans hit different paths (LLM is always HITL; humans go through
their own rationale check).

## Why a single number

Materiality in accounting practice is famously squishy ("is $50k material
for a $10M revenue company?"). closegate deliberately picks a single
configurable threshold rather than a percentage-of-something formula
because:

1. **Auditable.** Your auditor wants to know "what's your materiality?"
   The answer is a number in `policy.yaml`. They can verify it matches
   what the audit committee approved.
2. **Reviewable.** Changes to the number are PR-reviewed (your
   `policy.yaml` change-management policy enforces this).
3. **Comparable.** Across teams, vendors, and audit cycles, a single
   number is easier to discuss than a multi-variable formula.

If your reporting context needs more sophistication (separate thresholds
per account category, percentage-of-revenue calibration), encode it in
the `account_sensitivity` map per-account rather than complicating the
global threshold.

## How to set it

The right number depends on your reporting size. Common framings:

| Stage | Typical threshold | Rationale |
|---|---|---|
| Pre-revenue / seed | $1,000–$5,000 | Smaller so the gate fires often enough to catch real errors |
| Series A B2B SaaS ($5M–$20M ARR) | $5,000–$25,000 | ~0.5–1% of expected ARR |
| Series B / public-company prep | $25,000–$100,000 | Calibrated with your external auditor before IPO conversations |
| Public company | Fraction of pre-tax income or revenue | Computed annually; documented in the audit committee minutes |

**Document the rationale in `policy.yaml`'s `description` field.**
Auditors read this. "$10,000 because that's roughly 1% of our forecast
annual revenue, approved by audit committee on 2026-03-15" is much
better than just "$10000".

## What happens above materiality

The gate routes the action through HITL:

```
LLM proposes a $25,000 match (above $10k threshold)
                ↓
recon-operator skill calls confirm_match(...)
                ↓
policy.gate(CONFIRM, ...) returns RequireHumanApproval
                ↓
The agent surfaces an approval envelope in the UI
                ↓
A human (different actor) clicks Approve with required rationale
                ↓
policy.gate(CONFIRM, ...) with the human actor returns Allow
                ↓
Match → CONFIRMED, audit row records both actors + rationale
```

The envelope carries the verbatim rule text from `policy.yaml` — your
human reviewer sees not "POLICY_VIOLATION code 7" but the actual
sentence they (or their auditor) cares about.

## Above-materiality human confirms require rationale

Even when a human is doing the confirm directly, above-materiality
confirms must include a non-empty `rationale`:

```python
if match.amount_usd > self.cap and not (rationale and rationale.strip()):
    return Deny(self._clause(PolicyReason.MISSING_RATIONALE))
```

This is the second control. Materiality says "humans must approve large
matches"; the rationale rule says "humans must *explain* their large
approvals".

The verbatim rule text comes from the PE-brief override-logging rule:

> *"Override logging: when a human overrides the system's recommendation
> (confirms a flagged exception, rejects a proposed match), the rationale
> must be captured in the audit trail"*

## Per-account overrides

Some accounts need stricter handling regardless of amount. Use
`account_sensitivity` in `policy.yaml`:

```yaml
account_sensitivity:
  "1030":
    reason: "Customer funds — regulatory segregation"
    tier_override: T2
  "5030":
    reason: "Contractor fees — 1099 reporting + bank-change attack surface"
    tier_override: T2
```

Any match touching a `tier_override: T2` account routes to HITL regardless
of materiality. This is how closegate handles the controller's "the
dollar amount doesn't matter, this account is special" intuition.

## Anti-patterns

### Setting materiality too low

If everything escalates, your reviewer learns to click Approve without
reading. The gate is then theatre, not control. Tune so 5–10% of the
period's matches escalate — enough that reviewers actually pay
attention, not so many that they bulk-approve.

### Setting materiality too high

If nothing escalates, the gate is just rubber-stamping. A pre-revenue
startup with a $1M threshold isn't enforcing anything. Calibrate to
your scale.

### Changing materiality mid-period without review

Don't. The PR-review process for `policy.yaml` exists because changing
materiality mid-period is the classic audit finding: "the company
changed the threshold to make their close numbers". Always change
materiality at fiscal-year boundaries with audit-committee approval.

## How auditors test materiality

Standard sampling pattern:

```sql
-- Sample 25 above-materiality matches confirmed during the period
SELECT
  a.ts, a.actor_id, m.amount_usd, m.match_type, a.rationale
FROM audit_events a
JOIN matches m ON m.id = a.match_id
WHERE a.event_type = 'MATCH_CONFIRMED'
  AND a.ts BETWEEN '2026-04-01' AND '2026-05-01'
  AND CAST(m.amount_usd AS DECIMAL) > 10000
ORDER BY RANDOM()
LIMIT 25;
```

For each sampled row, the auditor confirms:

1. `a.actor_id` is a human (`human:*`)
2. `a.actor_id != m.proposed_by` (SoD)
3. `a.rationale` is non-empty and meaningful (not "ok" or "lgtm")
4. The amount is captured at full Decimal precision

closegate's data model makes all four lookups trivial.

## Where to go next

- [The policy gate](the-policy-gate.md) — the chokepoint
- [Segregation of duties](segregation-of-duties.md) — the SoD story
- [Currency and rounding](../reference/currency-and-rounding.md) — Decimal semantics for the threshold
- [Audit trail](audit-trail.md) — what gets recorded when the gate fires
