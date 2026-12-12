---
title: closegate monthly close runbook — controller's close-week template
description: The closegate monthly close runbook your champion follows during close-week. Pre-close feed checks, day-by-day cadence, and the controller's review steps.
schema_type: HowTo
---

# Operations: monthly close runbook

<div class="answer-box" markdown>
**Run your monthly close with closegate** using the runbook your
champion follows during close-week. Owned by the controller and updated
after each close, it walks the pre-close feed checks, the day-by-day
cadence inside the close window, and the post-close review. This page
is the template — fork it into your team's own runbook and edit.
</div>

This page is the template — fork it into your team's own runbook and
edit per your specifics. The structure is what's worth keeping.

## Pre-close (last 5 business days of the period)

### T-5 — feed health

Verify every ingestion adapter is healthy:

```sh
closegate-engine ingest health
# Expected: every shipped adapter reports healthy=True with recent last_success_utc
```

If any adapter is unhealthy, fix before close. Common causes:

- API key expired (check secrets manager)
- Vendor schema drift (the schema_fingerprint mismatch will be in the
  ingestion-job FSM error)
- Network connectivity (firewall change, VPN tunnel down)

### T-3 — policy review

Diff `policy.yaml` against the prior close:

```sh
git diff <last-close-tag> -- policy.yaml
```

If non-empty, verify each change went through PR review. If a material
change (materiality threshold, new constraint_hard_rule) hasn't been
audit-committee approved, **defer it to the next close**.

### T-1 — eval-harness check

```sh
closegate-engine eval run --dimension all
cat evals/results/latest/report.md
```

Verify all 4 dimensions pass. A regression here means a policy or model
change has broken something — investigate before close, not during.

## Close-week

### Day 1 (Monday) — load + initial scan

**Morning:**

```sh
# 1. Pull fresh data via your ingestion adapters
closegate-engine ingest run --period 2026-04

# 2. Run the matcher pipeline
closegate-engine recon

# 3. Get the KPI snapshot
closegate-engine state
```

Expected output: ~60% of GL entries auto-confirm; ~30% surface as
PROPOSED_MATCH (pending review); ~10% as exceptions or unmatched.

**Afternoon:** Champion opens the Workspace tab; reviews the first
batch of pending matches. Aim for ≤2 hours/day on the queue this week.

### Days 2–4 (Tuesday–Thursday) — clear the queue

**Each morning:**

1. Run the aged-exception sweeper:
   ```sh
   closegate-engine sweeper aged-exception --threshold-days 5
   ```
2. Check the dashboard for new red-banner alerts (multi-tz overlaps,
   above-materiality flooding)
3. Review the agent's overnight proposals (it ran via cron during
   off-hours)

**Each afternoon:** Work through the approval inbox. For above-
materiality matches:

- Read the agent's reasoning
- Verify the side-by-side diff makes sense
- Approve with rationale (or reject with rationale)
- Escalate the genuinely ambiguous to the controller (T3 dual-human)

### Day 5 (Friday) — exception resolution + close

**Morning:** Clear remaining exceptions. For each:

- If matchable: propose the match (LLM or human), get T2 approval
- If genuine difference: `flag_exception` with rationale; document for
  next period
- If aged > 5 days: the sweeper has already escalated; controller
  reviews the manager-resolve path

**Midday:** Run the close summary:

```sh
closegate-engine summary --account-code 1110
closegate-engine summary --account-code 5030
# ... for each material account
```

Pull `evals/results/latest/report.md` for the close package.

**Afternoon:** Initiate period close (M2 will surface this in the UI;
today via direct DB):

```sql
-- The period_close FSM transitions OPEN → CLOSING
-- Controller signs off next; finalize requires distinct actor
```

**End of day:** Period in CLOSING state. Controller's sign-off
finalizes Monday morning.

### Day 6 (Monday post-close) — sign-off + lock

Controller reviews the agent's close summary one final time, signs
off via `period_close finalize` (T2 — must be distinct from the
day-1 initiator).

The audit log now has a clean per-period record:

- Every match's confirmation chain
- Every blocked event with verbatim rule text
- The sweeper's escalations
- The controller's sign-off

Archive the period:

```sh
# Snapshot the DB to immutable cold storage
aws s3 cp data/recon.db s3://your-bucket/closegate/periods/2026-04/recon.db \
  --region us-east-1 \
  --acl bucket-owner-full-control
# Object Lock policy on the bucket should enforce 7-year retention
```

Tag the policy file in git:

```sh
git tag close-2026-04
git push --tags
```

## Post-close

### Lessons-learned

After each close, the champion holds a 30-min review with the team:

- What surfaced as new patterns?
- What policy tunings should land before next close?
- Were any aged exceptions avoidable?
- Were any controls over- or under-applied?

Update `policy.yaml` (PR-reviewed) for the next close.

### Quarterly

Once per quarter:

- Review materiality threshold against current reporting size
- Re-run the eval harness against the prior 3 months' data
- Refresh the AI risk register entry per
  [risk register impact](../for-cfos/risk-register-impact.md)

## What to do when things go wrong

### Anthropic API down

The agent loop is unavailable. The deterministic matcher pipeline still
works:

```sh
closegate-engine recon  # works without Claude
```

Manually review proposals via the Workspace UI. Resume agent when
service is restored.

### Ingestion adapter fails mid-close

The ingestion-job FSM transitions to FAILED. Investigate via:

```sh
closegate-engine ingest history --status failed --limit 10
```

Common fixes: re-auth the adapter, force-refresh the schema_fingerprint
after a vendor schema change (review carefully).

### Eval-harness regression mid-close

Don't ignore it — it likely indicates a policy or data issue. Pause new
auto-confirms by raising materiality temporarily, investigate the
regression, fix, run again.

### Audit-verify failure

This is **SEV-1**. The append-only triggers may have been bypassed
(possible only via direct DB file replacement). Halt the close, snapshot
the current DB to forensic storage, restore from the most recent
verified backup, file a security report per
[SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md).

### See also

- [Incident playbook](incident-playbook.md) — for serious failures
- [Concurrency model](../for-engineers/concurrency-model.md) — what
  happens during crashes
- [The 30/60/90 pilot plan](../adoption/30-60-90-pilot-plan.md) — the
  pre-production version of this runbook
