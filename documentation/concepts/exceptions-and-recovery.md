---
title: Exceptions and recovery in closegate close workflows
description: What happens when closegate reconciliation can't reach a clean answer — the three categories of exception, aged escalation, and the recovery discipline shipped for each.
---

# Exceptions and recovery

<div class="answer-box" markdown>
**Reconciliation can't always reach a clean answer**, and closegate ships explicit discipline for the cases where it doesn't. The framework distinguishes three categories of exception — genuine long-tail mismatches, policy-mandated aged escalations, and system-recovery scenarios — and provides a finite-state lifecycle, a nightly sweeper, and verbatim escalation rules for each. Every transition writes an audit row your controller and external auditor can sample.
</div>

## The three categories

### 1. Genuine exceptions (the long tail)

A GL entry exists with no plausible SL counterpart, or vice versa.
This is normal — every close has them. The pattern:

1. The deterministic matcher pipeline (exact → multi-to-one →
   fuzzy) doesn't propose a match
2. The LLM agent calls `investigate_exception` to look at near-
   misses
3. If a plausible match emerges, agent calls `propose_match` (always
   T0 → HITL via override-policy)
4. If nothing plausible, agent calls `flag_exception` with a
   rationale

The audit row says `ENTRY_FLAGGED`. The entry transitions to
`EXCEPTION` state. The exception lifecycle FSM picks it up from there
(see [State machines](state-machines.md)).

### 2. Aged exceptions (the policy-mandated escalation)

`policy.yaml` typically declares:

```yaml
constraint_hard_rules:
  - "All exceptions older than 5 business days must be flagged for escalation to the finance controller."
```

closegate ships a sweeper for this — `closegate_engine.workers.aged_exception` —
which:

1. Scans entries in `EXCEPTION` state nightly (or hourly, your call)
2. Computes `business_days_between(entry.ts, today, calendar)` per
   the entity's calendar
3. Writes an `EXCEPTION_ESCALATED` audit row for any entry past
   threshold
4. Optionally fires an outbox event (Slack / email / ticket)

Run via:

```sh
closegate-engine sweeper aged-exception \
    --threshold-days 5 \
    --calendar US_FEDERAL \
    --outbox-event exception.escalated.slack
```

Idempotent — re-running on the same period produces no duplicate
audit rows. Suitable for cron.

### 3. System failures (the recovery story)

Things that go wrong at the infrastructure level:

| Failure | What recovers it |
|---|---|
| Process crash mid-transaction | SQLite ROLLBACK on next connect; no half-committed state (the [atomic-transaction discipline](../for-engineers/concurrency-model.md#the-atomic-transaction-discipline)) |
| Outbox dispatcher fails repeatedly | OutboxWorker dead-letters after `max_attempts`; the failed event surfaces in the operations queue |
| Schema drift on an ingest source | Ingestion-job FSM transitions to `FAILED`; the next ingest blocks until a human reviews the new schema |
| Recovery sweeper finds orphaned `RUNNING` workflow run (M3+) | Transitions to `FAILED` with audit note; the operator decides whether to retry |
| Approval envelope expires before human acts | Sweeper transitions to `EXPIRED`; originator decides whether to re-propose |

Most of these have shipped today; the `recovery` sweeper (for
orphaned `workflow_run` / `agent_session` records) ships in M2 alongside
the workflow_run table additions.

## What the dead-letter queue means

The OutboxWorker's `DEAD_LETTER` status isn't "give up"; it's "this
needs a human". Production deployments surface dead-letter events in
the operations UI:

```sql
SELECT id, event_type, attempts, last_error, dead_letter_at_utc
FROM outbox
WHERE status = 'DEAD_LETTER'
ORDER BY dead_letter_at_utc DESC;
```

A typical dead-letter is:

- Slack channel was archived → can't notify; either re-target or
  manually message
- Webhook URL changed → update the dispatcher and replay
- Downstream system rejected the payload → fix the contract
  on either side

closegate doesn't auto-replay dead-letter events; that's a human
decision.

## What the controller's queue looks like

A typical Monday morning during close-week:

```
Pending review:        47 (12 above materiality)
Aged > 5 days:          3 (escalated last night)
Approval expired:       1 (re-propose or dismiss)
Outbox dead-letter:     0
Sweeper run:           ✓ 02:00 UTC last night, 3 escalated, 0 already-escalated
```

Each of those numbers is a query closegate's audit log answers in
under 100ms. The dashboard widgets ship as part of the M2 UX upgrade;
the underlying queries work today.

## Why "exceptions" is the right framing

The temptation in any AI-augmented system is to label everything that
needs a human "an error". closegate deliberately uses `EXCEPTION`
because:

- The accounting profession uses it consistently — "exceptions to
  controls" is auditor language
- It's neutral about who's at fault — sometimes the data is wrong;
  sometimes the policy is wrong; sometimes it's a genuine novelty
- It separates the *state* (this entry needs attention) from the
  *outcome* (resolved by matching, dismissed as a false positive,
  escalated to manager, force-closed under T3 dual-approval)

The exception lifecycle FSM models all four outcomes; see
[State machines](state-machines.md) for the diagram.

## Aged-exception escalation pattern

When the sweeper escalates an exception, what should the controller
do?

1. **Pull the audit row.** Read the agent's reasoning (if any) and
   the original entry's data.
2. **Decide the category:**
   - **Stale data** — the upstream feed missed an entry. Re-import
     the period; re-run reconciliation.
   - **Policy gap** — the matcher pipeline doesn't recognize the
     pattern. Add a new matcher (M2) or update the fuzzy-tolerance
     policy.
   - **Genuine novelty** — a new vendor, a new transaction type.
     Document it; the next close will recognize it.
   - **Force-close** — the period must close and the exception is
     accepted as a known difference. Use the T3 `resolve_dual` path
     with a co-approver.
3. **Document.** Whichever path, the rationale lives in the audit
   row; auditors will read it.

## Where to go next

- [State machines](state-machines.md) — the exception lifecycle FSM
- [HITL approvals](hitl-approvals.md) — how flagged exceptions become approval envelopes
- [The policy gate](the-policy-gate.md) — what the gate does on the way to flagging an exception
- [Concurrency model](../for-engineers/concurrency-model.md) — the recovery primitives
