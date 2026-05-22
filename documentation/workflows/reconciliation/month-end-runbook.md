---
title: Month-end reconciliation runbook
description: A T-minus to T-plus closegate runbook for the recon-specific subset of close week, assuming a 5-business-day US federal close calendar with HITL approvals.
schema_type: HowTo
---

# Reconciliation — month-end runbook

<div class="answer-box" markdown>
**This is the recon-specific subset of closegate's close week** — a T-5 through T+5 runbook for the 5-business-day US federal close. It covers the pre-close audit-verify and eval-run gates, the period cutoff snapshot, the recon pass on Day 1, the HITL queue triage on Days 2-3, and the auditor-ready audit-log archive on T+5. Adjust per your team's actual cadence and `policy.yaml` calendar.
</div>

The recon-specific subset of close week. For the broader operational
sequence (close communications, journal-entry posting, reporting
deadlines), see [operations / monthly close](../../operations/monthly-close.md).

This runbook assumes a 5-business-day close on the US federal calendar.
Adjust per your team's actual cadence + your `policy.yaml` calendar.

## T−5 (Friday before close week)

- [ ] Run [`closegate-engine audit verify`](../../reference/mcp-tools.md)
  on production. Must exit 0. If not, **stop** and investigate.
- [ ] Run `closegate-engine eval run --dimension all`. Numbers within
  expected range. If not, **stop**.
- [ ] Confirm the [data readiness checklist](../../adoption/data-readiness-checklist.md)
  for the upcoming period — adapter health green, schema fingerprints
  unchanged, period close-window confirmed.
- [ ] Confirm the
  [multi-tz close-overlap banner](../../concepts/multi-tz-close-overlap.md)
  shows no surprises. Document the agreed fold-or-hold rule for any
  overlap window.

## Day 1 — period start

- [ ] **Cut the period boundary.** Backup `data/recon.db` (the close
  cutoff snapshot). Tag the backup with the period code (e.g.
  `recon-2026-04-CUTOFF.db`).
- [ ] **Run the recon pass.** `closegate-engine recon`. Capture the
  summary numbers:
  - proposed
  - auto-confirmed
  - requires approval
  - GLs unmatched
  Stash in your close working paper.
- [ ] **First triage sweep.** Work the *Above materiality* filter on
  the awaiting-review queue — these are the items audit will look at.
  Approve or reject with rationale. Time-box: 60 min.
- [ ] **Read the anomaly panel.** Any HIGH signal needs same-day
  attention; MED can wait until Day 2 unless it's a sensitive account.

## Day 2 — clearing the queue

- [ ] **Bulk-clear sub-threshold exact matches** via the M2.1 batch
  flow. One rationale ("Q close review verified"), select-all on the
  *Exact* filter, Approve. The gate confirms each one independently
  with your identity on every audit row.
- [ ] **Investigate unmatched GLs** via the exceptions queue. Each
  needs a decision: manually match, flag as EXCEPTION with rationale,
  or carry forward.
- [ ] **Handle escalations.** The escalation inbox shows everything
  pending a manager's review. If you're the named approver, resolve
  with confirm/reject — the SoD check enforces approver ≠ requestor.

## Day 3 — supplementary review

- [ ] **Cross-currency checks** if you have multi-currency entries.
  The FX rate used at booking lives on each match's audit row; spot-
  check a sample against the day's FRED reference.
- [ ] **Intercompany checks** if multi-entity. Use the per-entity
  breakdown to confirm intercompany matches balance both sides.
- [ ] **Reasoning replay sweep.** Open 3–5 random matches with
  `source = llm` in the
  [glass-box audit drilldown](../../concepts/reasoning-replay.md);
  confirm the LLM's reasoning quoted the policy clause on every
  refusal (`POLICY_VIOLATION` event with `rule_text`).

## Day 4 — audit prep

- [ ] **Generate the close summary** per account:
  ```sh
  for acct in 1110 1120 1030 2010 4010; do
    closegate-engine close-summary --account $acct > close-summary-$acct-2026-04.json
  done
  ```
- [ ] **Sample for the auditor's PBC.** See the
  [sample PBC list](../../for-auditors/sample-pbc-list.md). Pre-
  pulling the artefacts saves audit-week thrash.
- [ ] **Run audit-events tail + verify** one more time. Stash the
  output with the close working paper.

## Day 5 — close + handoff

- [ ] **Lock the period.** Run the period-close FSM transition
  (`closegate-engine period close --period 2026-04`). This is a T3
  action — requires dual SoD approval. After close, the only path
  back is a `REOPENED` transition which also requires dual approval +
  full audit (intentionally inconvenient).
- [ ] **Snapshot the closed DB.** Backup as
  `recon-2026-04-CLOSED.db`. This is the immutable artifact your
  auditor sees.
- [ ] **Brief the controller.** One-paragraph summary: starting
  counts, auto-confirmed, HITL-approved, exceptions carried forward,
  any escalations resolved. The
  [SaaS startup case study](../../case-studies/saas-startup-50-person.md)
  has a sample narrative.

## After close

- The next period begins implicitly on Day 1 of the next month —
  closegate doesn't gate "starting the new period"; the matcher will
  pick up new entries automatically.
- The closed period's data stays queryable read-only. Any historical
  review uses the same audit-events table — no separate reporting
  pipeline needed for the standard sample sizes.

## Anti-patterns to avoid

- **Don't bulk-approve a flood.** If the inbox suddenly has 500 items,
  pause the recon pass and investigate the input — usually a policy
  edit or an upstream adapter drift. See
  [incident playbook — aged-exception flood](../../operations/incident-playbook.md#sev-2-aged-exception-flood).
- **Don't share an actor id during close week.** Every action under a
  shared `human:close-team` actor undermines SoD. If you need a
  service account, name it (`engine:nightly-recon`) and document its
  scope.
- **Don't reopen a closed period without audit notice.** The framework
  enforces dual approval; the trail is visible; your auditor will ask.

## What's next

- [Troubleshooting](troubleshooting.md) — when the numbers don't add up
- [Operations / monthly close](../../operations/monthly-close.md) — the
  superset, including everything that isn't recon
- [Operations / incident playbook](../../operations/incident-playbook.md)
  — for the bad-day path
