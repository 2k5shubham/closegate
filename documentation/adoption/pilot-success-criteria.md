---
title: closegate pilot success criteria
description: Four binary criteria plus continuous metrics that define a successful closegate pilot at day 90 — measure go-live against rules you wrote down before sentiment takes over.
---

# Pilot success criteria

<div class="answer-box" markdown>
**What does "the closegate pilot worked" actually look like at day 90?** Answer it in advance so the go-live decision is measured against criteria you wrote down before sentiment took over. A pilot succeeds when all four are true: audit team has approved a path to production, the team prefers the new workflow (≥4/5 average), at least one full close ran end-to-end on closegate, and `closegate-engine audit verify` exited 0 every check.
</div>

What does "the pilot worked" actually look like at end-of-90 days?
This page gives you the answer in advance — so the go-live decision is
measured against criteria you wrote down before sentiment took over.

## The shape of success

A closegate pilot is successful if **all four** of these are true at
day 90:

1. **The audit team has approved a path to production.** Not just a
   thumbs-up — a documented sign-off on the `policy.yaml`, the
   sample PBC, and the controls walkthrough.
2. **The team prefers the closegate workflow to the prior workflow.**
   Measured by a 1–5 satisfaction score from every participant. ≥4
   average + zero scores of 1 or 2.
3. **At least one full close has run end-to-end on closegate.** Not
   a parallel run — closegate was the system of record for at least
   one close cycle.
4. **No audit-trail integrity violation occurred during the pilot.**
   `closegate-engine audit verify` exited 0 on every check.

## The metrics

Beyond the four binary criteria above, track these continuously:

| Metric | Day-30 baseline | Day-90 target |
|---|---|---|
| Time to close (business hours) | record honestly | ≤ 80% of baseline |
| HITL approvals per close | record | record (no target — this is a tracking metric, not a goal) |
| % of matches auto-confirmed | 0% (Rung 1) | 30–70% depending on rung |
| Average rationale length on rejections | record | ≥ 50 chars (terse rationales hide problems) |
| Aged exceptions ≥ 5 business days | record | ≤ 50% of baseline |
| Eval headline numbers | first run | within 2 pp of first run |

## Common patterns

### Successful pilots look like

- The controller can finish the proposed-match queue in **one
  morning** instead of **2.5 days**.
- The auditor's first-pass workpaper request is satisfied **without
  the team scrambling** — closegate's audit log is the artifact.
- The team **stopped asking** "did the matcher get this right?"
  because they can see why any decision was made, with the rule that
  made it, in the audit log.
- One person who was previously buried in reconciliation gets
  promoted out of it — the team's bench grows by 0.5–1 FTE of
  capacity for higher-value work.

### Failed pilots look like

- **Data quality failures masquerading as framework failures.** The
  matcher produces lots of false positives → the team blames
  closegate → digging in shows the source-system account codes
  changed mid-period. Closegate didn't fail; the upstream data did.
  See [data readiness checklist](data-readiness-checklist.md).
- **Adoption failures masquerading as framework failures.** Two
  team members never logged into the workspace; the third did all
  the work; the third burned out; sentiment crashed. Closegate
  needs distinct human actors to enforce SoD; if your team can't
  commit three distinct people to the queue, the framework's
  controls don't fire.
- **Policy failures masquerading as framework failures.** Materiality
  threshold set too low → every match needs HITL → team drowns. Not
  a closegate problem; a calibration problem. See
  [materiality](../concepts/materiality.md).
- **Engineering failures.** The MCP server crashes weekly; the
  outbox doesn't drain; backups don't run. These are operational
  problems that any framework would inherit. They have to be solved
  before go-live, not after.

## How to run the day-90 readout

At day 90 the pilot team holds a 60-minute readout with the audit
team + CFO + CIO. Agenda:

1. **Show the four binary criteria.** Pass or fail, each. (10 min)
2. **Walk one closed period end-to-end** in the workspace + audit
   log. The auditor on the call asks for one specific match; the
   pilot lead pulls up the glass-box replay; the audit chain
   demonstrates itself. (15 min)
3. **Show the controls mapping.** Use the
   [auditor one-pager](../for-auditors/one-pager.md) as the script;
   the auditor identifies any gaps. (15 min)
4. **Walk the dollar costs.** ROI calculator output from
   [for-cfos/roi-calculator.md](../for-cfos/roi-calculator.md) +
   actual measured hours saved. (10 min)
5. **Decision.** Go-live? Extend the pilot? Walk away? Document the
   decision + the date. (10 min)

## What to do with each outcome

### Decision: go-live

- Sign off on the production `policy.yaml`. Tag it in version
  control as `policy-v1.0-production`.
- Stand up the
  [incident playbook](../operations/incident-playbook.md) on-call
  rotation.
- Schedule the first audit-evidence review for ~45 days post-go-
  live (catches anything the pilot didn't surface).
- Plan a 90-day post-go-live retrospective with the same audience.

### Decision: extend

- Document what specifically is still uncertain. The most common
  extension reasons: more historical data needed, more team members
  trained, one specific anomaly pattern still unexplained.
- Set a hard new end-date — don't let the pilot drift indefinitely.
- Re-score against this page at the new end-date.

### Decision: walk away

- Document the specific failures so a future re-evaluation has
  signal. ("We failed criterion 3 because team capacity wasn't
  available for a real close.")
- Keep the audit-log artifact from the pilot period — even if you
  don't continue, the audit work you did during the pilot is real
  and reusable.
- Schedule a "revisit in 6 months" calendar item. Adopters who walk
  away on data-readiness grounds often come back successfully after
  fixing the data.

## See also

- [Data readiness checklist](data-readiness-checklist.md) — the
  pre-flight
- [30/60/90 pilot plan](30-60-90-pilot-plan.md) — the structure the
  pilot follows
- [Stakeholder briefing](stakeholder-briefing.md) — the deck for
  the day-90 readout
- [For CFOs / ROI calculator](../for-cfos/roi-calculator.md) — the
  dollar number
