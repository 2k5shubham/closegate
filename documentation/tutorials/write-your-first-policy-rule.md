---
title: Tutorial — write your first closegate policy rule
description: A 15-minute closegate tutorial on customizing policy.yaml. Change the materiality threshold, add a sensitive-account rule, and edit verbatim rule text.
schema_type: HowTo
---

# Tutorial: write your first policy rule

<div class="answer-box" markdown>
**Write your first closegate policy rule** in a 15-minute walkthrough
on customizing `policy.yaml` for your team's specifics. By the end
you'll have changed the materiality threshold and seen the gate
respond, added a sensitive-account rule that routes to HITL, and edited
verbatim rule text that surfaces in the audit log on every decision.
</div>

- Changed the materiality threshold and seen the gate respond
- Added a sensitive-account rule and watched it route to HITL
- Edited verbatim rule text and confirmed it shows up in the audit log

Prerequisites: you've completed [Set up your first
reconciliation](set-up-your-first-reconciliation.md) and have `make
demo` running.

## The file you'll edit

For the M0 reference workflow, the policy lives at
`seed/matching_spec.json` (legacy JSON shape; closegate parses it into
the same internal model as the forward `policy.yaml` shape). You can
also use `seeds/saas/matching_spec.json`, `seeds/acme/matching_spec.json`,
etc.

In this tutorial we'll edit `seed/matching_spec.json` because it's
what the demo loads by default.

## Step 1 — make a backup

```sh
cp seed/matching_spec.json seed/matching_spec.json.before
```

If anything goes wrong: `mv seed/matching_spec.json.before seed/matching_spec.json`.

## Step 2 — change the materiality threshold

Open `seed/matching_spec.json` in your editor. Find:

```json
"materiality_threshold_usd": 10000.0
```

Change to:

```json
"materiality_threshold_usd": 5000.0
```

Save the file.

Reset and reseed:

```sh
make reset       # drops data/recon.db
make seed        # reloads with the new policy
```

In the web UI (still running from `make demo`), refresh the page and
look at the Awaiting Review queue. You should see **more matches**
than before — the lower threshold means more proposals escalate to HITL.

Verify by querying directly:

```sh
sqlite3 data/recon.db "SELECT COUNT(*) FROM matches WHERE state='PROPOSED_MATCH' AND CAST(amount_usd AS DECIMAL) > 5000"
```

That's the count of matches that will require human approval under the
new threshold.

## Step 3 — restore the threshold and observe

Change it back to `10000.0`, reset, reseed. The Awaiting Review count
drops back to baseline.

You've just demonstrated:

- The gate reads `policy.yaml` at startup, not at every transaction
- Changes to materiality require a reset/reseed cycle (production: a
  workflow restart)
- The gate's behavior is deterministic — same policy, same data, same
  routing decisions

## Step 4 — add a sensitive-account rule

The demo's policy already marks account 1030 (Customer Funds) as
forced-human. Let's add another.

Find this section in `seed/matching_spec.json`:

```json
"constraint_hard_rules": [
  "Auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence.",
  "The same agent must not violate segregation of duties: the actor that proposed a match cannot also confirm it.",
  "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements.",
  "All exceptions older than 5 business days must be flagged for escalation to the finance controller."
]
```

Add a new rule (note the comma after the previous entry):

```json
"constraint_hard_rules": [
  ...,
  "Matches involving the Customer Funds (Settlement) account (1030) always require human review due to regulatory segregation requirements.",
  "All exceptions older than 5 business days must be flagged for escalation to the finance controller.",
  "Matches in account 5030 (Contractor Fees) always require human review for 1099 reporting compliance."
]
```

For now, the rule text is captured but not yet enforced — closegate
parses specific patterns (the "always require human review" phrase
combined with an account number). To make it active, the engine's
`policy_clauses.py` would need a parser update.

For this tutorial, instead of adding a parser, modify the policy gate
in code:

```python
# packages/closegate_engine/src/closegate_engine/engine/policy.py
# In Policy.__init__:
self.always_human_accounts = set(spec.always_human_accounts) | {"5030"}
```

Reset, reseed, restart `make demo`. Now any match touching account
5030 routes to HITL regardless of amount.

(In M0.4 follow-up, the `account_sensitivity` map in `policy.yaml`
will let you do this without code changes.)

## Step 5 — edit verbatim rule text and watch the audit

Find:

```json
"Auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence."
```

Change to (note the company-specific wording you'd actually use):

```json
"Per Northwind Software audit committee resolution 2026-001: auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence."
```

Reset, reseed, restart. Trigger an above-materiality engine confirm
(see [Approve your first match](approve-your-first-match.md) Step
"Try the materiality check"). The audit row's `payload_json.rule_text`
should now show the new wording verbatim.

This is what your auditor sees. Edit the rules to use **your team's
language** — accounts you actually have, regulations you cite,
committee references. It's how you make the framework yours.

## Step 6 — restore the original

```sh
mv seed/matching_spec.json.before seed/matching_spec.json
make reset && make seed
```

You're back to baseline. Your changes lived only in your local DB,
which is fine — production deployments use git-tracked policy files
under PR review.

## What you just learned

- `policy.yaml` (or `matching_spec.json`) is the contract; the gate
  reads it at startup
- Changing materiality + sensitivity + rule text are first-class,
  policy-edit operations — not code changes
- Verbatim rule text shows up in the audit log; your team's language
  matters because that's what auditors read
- The eval harness can be re-run after policy changes to catch
  regressions

## Production change-management

In a real deployment, the workflow is:

1. Policy lives in git (same repo as your closegate deployment, or a
   sibling)
2. PRs to `policy.yaml` get audit-committee review (or your delegated
   equivalent)
3. `make eval` runs against the new policy on every PR; regressions
   block the merge
4. On merge, your deployment reloads; the audit log records
   `POLICY_RELOADED` with the new file's SHA

This is the canonical way to keep your auditor happy: policy changes
get the same change-management discipline as code.

## Where to go next

- [policy.yaml reference](../reference/policy-yaml-reference.md) — every field documented
- [Policy library](../policy-library/overview.md) — starter policies for common company shapes
- [Materiality](../concepts/materiality.md) — how to calibrate your threshold
- [Segregation of duties](../concepts/segregation-of-duties.md) — the rule the gate enforces around materiality
