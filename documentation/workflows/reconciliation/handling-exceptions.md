---
title: Handling reconciliation exceptions in closegate
description: How closegate triages reconciliation exceptions after a recon pass — proposed matches, unmatched GL entries, and manually flagged items — with workflows for each path.
schema_type: HowTo
---

# Reconciliation — handling exceptions

<div class="answer-box" markdown>
**After a closegate recon pass, three kinds of items need human attention**: proposed matches awaiting confirm/reject in the inbox queue, unmatched GL entries the matcher couldn't pair, and exceptions the team or agent flagged with a recorded rationale. This page walks each triage path, the policy gate's role, and the audit-log entries each action emits so SoD and materiality controls stay intact.
</div>

After a recon pass, three kinds of items need human attention:

1. **Proposed matches** awaiting confirm/reject (the inbox queue)
2. **Unmatched GL entries** the matcher couldn't pair
3. **Flagged exceptions** — items the team or the agent escalated out
   of the normal flow with a recorded rationale

This page covers all three.

## The three triage paths

```
   ┌─────────────────────┐
   │   Recon pass runs   │
   └──────────┬──────────┘
              │
       ┌──────┼──────────┬─────────────┐
       ▼      ▼          ▼             ▼
   AUTO-     PROPOSED   UNMATCHED    EXCEPTION
   CONFIRMED (HITL)     (matcher     (manually
                        had no       flagged)
                        candidate)
```

## Path 1 — proposed matches awaiting HITL

These are matches the engine produced (or an LLM proposed) that the
gate routed to a human:

- Above materiality
- Fuzzy or multi-to-one strategy (auto-confirm not allowed per policy)
- Sensitive account (forced HITL regardless of amount)
- LLM-source (override policy requires confirmation regardless of amount)

The fast path:

1. Open the workspace; the *Awaiting review* queue is the left column.
2. Filter by *Above materiality* if you want to handle the biggest
   first. Search by counterparty / GL id / reference for targeted
   review.
3. Click a card → see the side-by-side GL ↔ SL diff with amount
   variance highlighted.
4. **Approve** (rationale required if above-materiality) or **Reject**
   (rationale always required).
5. Or use batch select: tick multiple cards → the sticky bottom action
   bar appears with totals + Approve / Reject buttons. The gate
   evaluates each one independently — SoD or materiality blocks
   surface per-match in the result modal.

If you can't decide solo, **escalate** — see Path 4 below.

## Path 2 — unmatched GL entries

The matcher couldn't pair these. Usually one of:

- Timing skew (SL entry will land tomorrow)
- Wrong counterparty in the source data (your bank renamed the vendor)
- Cross-currency / FX rate gap
- True missing entry — the SL side hasn't been reported yet

The workflow:

1. Open the workspace's *Exceptions queue* (right column).
2. Sort by severity (HIGH = big + aged; MED = big OR aged; LOW = small
   and recent).
3. Click an entry → the operator chat overlay surfaces near-miss
   candidates the LLM agent computed via
   [`investigate_exception`](../../reference/mcp-tools.md).
4. Three outcomes per item:
   - **Match it manually** — pick the right SL candidate, propose the
     match, confirm (writes the audit row under your identity).
   - **Flag as EXCEPTION** with a rationale — moves it out of the
     "should match" queue and into "deliberately unmatched."
   - **Wait** — for time-skew items that will resolve when the next
     batch lands.

## Path 3 — flagged exceptions

Items already in state `EXCEPTION` have a rationale on file. The
follow-up:

1. Sort by age — anything older than the policy's
   `aged_exception.threshold_business_days` (default 5) is overdue and
   the **aged-exception sweeper** has escalated it to the financial
   controller.
2. Read the rationale on the row — the previous operator's note.
3. Decide:
   - **Re-investigate** if circumstances changed.
   - **Carry forward** by leaving the rationale + age — the audit
     trail will show it.
   - **Resolve** by either matching it manually or formally writing it
     off (separate journal entry workflow — not closegate's job).

## Path 4 — escalation

For anything that needs a second opinion, use **Escalate** on the
proposed-match card:

1. Click *Escalate* (amber-bordered button).
2. Enter the reason (required) and optionally a named approver
   (`escalated_to: human:alice`); leave blank for any approver.
3. The escalation writes a `MATCH_ESCALATED` audit row and queues an
   `escalation.notify` outbox event — Slack/Teams notifiers (if wired)
   post the card to the configured channel.
4. The named approver sees it in the **Escalation inbox** panel
   (above the Anomaly panel in the right column). They click
   *Resolve · confirm* / *Resolve · reject* / *Withdraw* (originator
   only).

The gate refuses self-escalation and forces the originator-vs-resolver
SoD on confirm/reject.

## Common patterns

### "We have 200 proposed matches; I don't have time to read each one."

- Filter to *Above materiality*. Approve those first with care.
- For everything else, batch-select the *Exact* matches (the matcher
  is conservative — exact matches under threshold rarely lie). Provide
  a single rationale like "Q2 close review verified for sub-threshold
  exact pairs"; the gate evaluates each one independently.
- The matcher's auto-confirm policy already filtered out the
  highest-confidence ones from your queue. Anything left is, by
  policy, supposed to take human time.

### "An LLM proposed a match that looks wrong."

- Reject it with the verbatim reason ("counterparty in the GL line
  is X, in the SL is Y — these are different parties"). The rejection
  goes into the audit log keyed to the LLM session id, which is what
  your eval harness uses to compute that LLM's match precision over
  time.

### "Same anomaly keeps coming up every period."

- Check the [anomaly panel](../../concepts/anomaly-signals.md) —
  duplicate references and sensitive-account postings are surfaced as
  named signals.
- If the pattern is real and persistent, **change the input or the
  policy**, not the dismissal. Adding the recurring vendor's account
  to `account_sensitivity` (force-HITL) or tightening
  `materiality_threshold_usd` will route the signal more usefully than
  dismissing each instance.

## What's next

- [Anomaly signals](../../concepts/anomaly-signals.md) — the deeper
  read on the duplicate / fat-finger / sensitive-account detectors
- [HITL approvals](../../concepts/hitl-approvals.md) — the approval
  envelope model
- [Month-end runbook](month-end-runbook.md) — where exception
  handling fits in the close-week sequence
