---
title: closegate automation comfort ladder
description: A five-rung closegate ladder answering how aggressively to auto-confirm reconciliation matches, with policy postures and the signals to climb or descend.
---

# Automation comfort ladder

<div class="answer-box" markdown>
**"How aggressively should I auto-confirm matches?"** is the single most-asked question after a closegate pilot. This page answers it with a five-rung ladder: each rung describes the `policy.yaml` posture, the operational signals that tell you you are ready to climb, and the signals that tell you to descend. The ladder is not a one-way ratchet — healthy teams move up and down deliberately as their data and team change.
</div>

"How aggressively should I auto-confirm matches?" is the single most-
asked question after a closegate pilot. This page answers it with a
five-rung ladder: each rung describes the policy posture, the
operational signals that tell you you're ready to climb, and the
operational signals that tell you to descend.

The ladder is not a one-way ratchet. Healthy teams move up and down it
deliberately as their data and team change.

## The rungs

### Rung 1 — observation only

**`policy.yaml`:** `auto_confirm: false` for every strategy.

Every match the engine produces lands in `PROPOSED_MATCH`. Every
confirmation requires a human + a rationale.

**When to be here:**

- First 30 days of any pilot
- After any audit finding that touched matching
- Whenever you've changed account code mappings in the upstream
  source

**Signal to climb:** 95%+ of exact-match approvals over the last
period had no rationale-required override and no human edited the
proposal before approving.

### Rung 2 — exact-match auto-confirm under tight threshold

**`policy.yaml`:**

```yaml
strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_usd: "1000"   # tight ceiling
  - name: fuzzy_match
    auto_confirm: false
  - name: multi_to_one
    auto_confirm: false
```

Exact matches under $1,000 (or your tight number) auto-confirm; the
audit row carries actor `engine:auto-confirm`. Everything else routes
to HITL.

**When to be here:** 60–90 days in, after Rung 1 has been quiet.

**Signal to climb:** 4+ consecutive close weeks with no auto-confirmed
match later being rejected on review.

**Signal to descend:** any auto-confirmed match later disputed by the
auditor or by a downstream consumer.

### Rung 3 — exact-match auto-confirm at materiality

**`policy.yaml`:**

```yaml
strategies:
  - name: exact_match
    auto_confirm: true
    auto_confirm_limit_usd: "10000"    # = materiality threshold
```

Exact matches up to your full materiality threshold auto-confirm.
Fuzzy / multi-to-one still HITL.

**When to be here:** typical steady state for an established team
with mature data, ~6 months into closegate use.

**Signal to climb:** see Rung 4.

**Signal to descend:** quarterly accuracy review on the
`engine:auto-confirm` audit set shows precision < 99.5%.

### Rung 4 — fuzzy auto-confirm under tight threshold

**`policy.yaml`:**

```yaml
strategies:
  - name: fuzzy_match
    auto_confirm: true
    auto_confirm_limit_usd: "1000"
```

Fuzzy matches (amount within tolerance, reference within edit
distance) under $1,000 auto-confirm. This is **the first
high-confidence rung that requires the eval harness to be running
quarterly** — fuzzy matches have a non-zero false-positive rate by
definition.

**When to be here:** rare; mostly for teams with very high-volume,
narrow-pattern transactions (e.g. high-volume payouts of similar
amounts).

**Signal to descend:** fuzzy auto-confirm precision drops below
99.0% in any quarterly eval.

### Rung 5 — multi-to-one auto-confirm

We do not recommend reaching Rung 5. Multi-to-one matches by
definition combine multiple SL entries against one GL — getting one
of them wrong contaminates the whole group. The audit risk per false
positive is higher than the time savings per true positive.

If you really need to auto-confirm multi-to-one, do it in a
custom-coded matcher with strategy-specific gating, not via the
shipped `auto_confirm: true` toggle.

## What stays HITL forever

Regardless of rung:

- **Sensitive accounts** (anything in `account_sensitivity` with
  `tier_override: T2`) — always HITL.
- **Above materiality** — auto-confirm is bounded by
  `auto_confirm_limit_usd`; anything above it is HITL.
- **LLM-source** — the override policy refuses LLM auto-confirm
  regardless of strategy. The reasoning: an LLM proposes; humans
  confirm.
- **T3 actions** — payment submission, period-close lock, journal
  posting to a closed period. These are dual-HITL by gate; auto-
  confirm doesn't apply.
- **Multi-tz close-overlap window transactions** (see
  [multi-tz close overlap](../concepts/multi-tz-close-overlap.md)) —
  surfaced as a banner for explicit operator decision.

## How to test a climb before committing

Don't change `policy.yaml` in production. The safe sequence:

1. Run the proposed change against the last 3 closes' data in a
   staging DB.
2. Inspect what would have auto-confirmed:
   ```sh
   closegate-engine matches CONFIRMED --filter source=engine:auto-confirm
   ```
3. Diff against what your humans actually approved in those periods.
   If the auto-confirm set is a strict subset of human-confirmed,
   you're safe to climb.
4. Commit the policy bump via `closegate-engine policy-migrate` (so
   the audit trail records the migration step).
5. Watch for two close weeks. If clean, the rung is yours.

## How to descend safely

If a signal says to descend (false positive in production, auditor
finding, schema drift), descend immediately. The cost of one bad
auto-confirm exceeds the cost of one period of slower close work.

```sh
# Apply the descent
git checkout -- policy.yaml   # or your version-control workflow
closegate-engine policy-migrate policy.yaml
# Restart the engine + agent
```

The audit trail will show the rung-down transition by virtue of the
`policy_version` bump on every subsequent gate decision. Your auditor
sees this as a strengthening of controls, not a weakening.

## Anti-patterns

- **"We auto-confirm everything because the agent is good."** No
  agent's accuracy survives upstream schema drift. Always have a
  HITL fallback for anything material.
- **"We descended once and now never climb back."** Healthy teams
  re-evaluate quarterly. Permanent Rung 1 wastes the framework's
  capacity.
- **"Our materiality is $100M so we set `auto_confirm_limit_usd:
  100000000`."** Materiality is the gate's HITL ceiling for *human*
  decisions, calibrated against your reporting size. Auto-confirm
  ceiling should be calibrated against the framework's *accuracy*,
  which is bounded below materiality. Use the eval harness numbers,
  not the audit-committee number.

## See also

- [Materiality](../concepts/materiality.md) — the deeper read on
  the threshold-as-control concept
- [What we automate](../concepts/what-we-automate.md) — the T0–T3
  tier model
- [Pilot success criteria](pilot-success-criteria.md) — when you
  know Rung 2 is safe
