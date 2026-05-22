---
title: closegate daily operations runbook — automated checks and triage
description: The closegate daily ops cadence for non-close weeks. Automated sweepers, exception triage, and the morning checks that keep the system quiet between closes.
schema_type: HowTo
---

# Operations — daily

<div class="answer-box" markdown>
**Run closegate day-to-day** with the cadence that keeps the system
quiet during the non-close weeks. Most days no human attention is
required; cron-driven sweepers drain the outbox, escalate aged
exceptions, and recover orphaned matches. This runbook tells you what
gets checked, who owns each check, and what triggers a page.
</div>

## Automated checks (no human)

These run as cron / systemd timers; your engineering team owns them.

| Cadence | Command | What it does | Alert on |
|---|---|---|---|
| Every 10 min | `closegate-engine sweeper outbox` | Drains `outbox` table to chat / email notifiers | DEAD_LETTER count > 0 |
| Every 10 min | `closegate-engine sweeper aged-exception` | Escalates exceptions past `aged_exception.threshold_business_days` | new escalation created |
| Every hour | `closegate-engine sweeper recovery` | Sweeps orphaned `PROPOSED_MATCH` rows from crashed transactions | rows recovered > 0 |
| Nightly 23:00 UTC | `closegate-engine audit verify` | Asserts append-only triggers are intact | exit code ≠ 0 |
| Nightly 23:00 UTC | `closegate-engine eval run --dimension all` | Runs the full eval harness | pass-rate drop > 2 pp vs. baseline |
| Nightly 23:30 UTC | Backup snapshot of `data/recon.db` to cold storage | 7-year retention bucket | snapshot age > 25 hours |

## Daily controller touch (5 min)

If anything fires on the alerts above, the controller's morning
check answers:

1. Open the workspace; scan the KPI strip.
2. Anomaly panel: any HIGH-severity signals overnight? Read the
   verbatim explanation; act or dismiss.
3. Escalation inbox: anything addressed to you?
4. Aged-exceptions sweeper: anything new escalated to "financial
   controller"?

If everything is empty, you're done.

## Weekly controller touch (15 min, Mondays)

- Read the eval-results report from the latest nightly run. Note any
  dimension where pass-rate trended down vs. last week.
- Read the audit-tail for the prior 7 days. Skim the `actor_id`
  column for anything unexpected (a service account that shouldn't
  have been active, an LLM session with way more confirms than usual).
- Confirm the backup pipeline ran every night.
- Confirm the multi-tz overlap banner didn't surface anything
  surprising (especially if a DST transition happened that week).

## What does *not* live in this runbook

- **Period close** — see [monthly close](monthly-close.md)
- **Audit prep** — see [audit season](audit-season.md)
- **Incidents** — see [incident playbook](incident-playbook.md)

## When daily checks find something

The decision tree:

- **Audit verify failed** → STOP. Incident playbook
  [SEV-1: tamper-evidence failure](incident-playbook.md#sev-1-tamper-evidence-failure).
- **Eval pass-rate dropped > 2 pp** → STOP processing new closes; do
  not auto-confirm anything. Investigate the input data (most common
  cause is schema drift in an upstream source).
- **Outbox DEAD_LETTER count > 0** → resolve before next close week.
  Usually the named Slack channel was archived or the bot token
  rotated.
- **New aged-exception escalation** → see
  [handling exceptions](../workflows/reconciliation/handling-exceptions.md).
- **Anomaly HIGH-severity** → act in the workspace.

## Calendar invites worth sending

- Monday 09:00 local: 15-min "morning closegate check" recurring
  for the controller.
- Last business day of each month, 17:00 local: 30-min "month-end
  close pre-flight" with the team going through the
  [before-you-start](../workflows/reconciliation/before-you-start.md)
  checklist.
- Quarterly: 60-min "eval review" with engineering, finance, and
  audit. Walks the rolling eval trend + any controlled rung-changes
  on the automation comfort ladder.

## See also

- [Monthly close runbook](monthly-close.md)
- [Quarterly close](quarterly-close.md)
- [Year-end close](year-end-close.md)
- [Incident playbook](incident-playbook.md)
