---
title: GL to subledger reconciliation overview
description: closegate's first reference workflow reconciles the general ledger against subledgers using three deterministic matchers plus an LLM with a full audit trail.
---

# Reconciliation — the reference workflow

<div class="answer-box" markdown>
**closegate's first reference workflow is GL ↔ subledger reconciliation** — the universally-applicable use case in US finance and the one most likely to fail under audit. closegate captures analyst judgment as policy rules plus an LLM with an audit trail, running three deterministic matchers (exact, fuzzy, multi-to-one) in priority order before any LLM proposal touches the gate.
</div>

closegate's first reference workflow is **GL ↔ subledger reconciliation**.
It's the universally-applicable use case in US finance and the one most
likely to fail under audit. This page is the walkthrough.

The walkthrough assumes you've run `make demo` against the `saas`
synthetic pack at least once. If you haven't, see the
[quickstart](https://github.com/esploro-group/closegate/blob/main/README.md#quick-start).

## What reconciliation actually is

Your general ledger is the book of record. Your subledgers (Stripe, your
bank, your payments processor, intercompany) are the source-of-truth for
the transactions that *should* have hit the GL. Reconciliation is the
process of asserting that every GL entry has a corresponding subledger
entry (and vice-versa), and explaining the gap when they don't match.

In an analyst's head: "this $26,106.97 GL line is the Stripe payout that
landed in the bank as $26,106.79. The $0.18 difference is the Stripe
processing fee, which is normal. Move on."

closegate captures that judgment as policy rules + an LLM with an audit
trail.

## The three matcher strategies

closegate ships three deterministic matchers that run in priority order
before the LLM gets involved:

| Strategy | What it matches | Tolerance | Auto-confirm? |
|---|---|---|---|
| `exact_match` | Same account, currency, amount, reference | $0.00 | Yes (below materiality) |
| `fuzzy_match` | Same account, currency, reference; amount within tolerance | $5.00 OR 0.1% of amount, whichever is greater | No (escalates to HITL) |
| `multi_to_one` | Multiple subledger lines sum to one GL line (or vice versa); matching account + reference prefix | Sum tolerance $1.00 | No (escalates to HITL) |

When the deterministic matchers don't find a match, the LLM is invited
to investigate. It uses `investigate_exception` (read-only) to enumerate
near-misses, then proposes a match via `propose_match` (T0) or flags an
exception via `flag_exception` (T1).

## What the agent does (in five minutes of close-time)

1. **`run_recon_pass`** — runs the deterministic pipeline. Auto-confirms
   exact matches below materiality. Surfaces fuzzy + multi-to-one
   proposals as `PROPOSED_MATCH`.
2. **`recon://status`** — the agent reads the KPI snapshot to orient.
3. For each `PROPOSED_MATCH` above materiality or in a sensitive
   account: **the gate routes to HITL**. The agent surfaces an approval
   envelope with the verbatim rule text.
4. For each unmatched GL entry: **`investigate_exception`** to find
   near-misses. The agent proposes a match (with reasoning) or flags
   the entry.
5. At the end: **`generate_close_summary`** for the controller's review.

## What the human does

Open the Workspace tab. The KPI strip shows:

- Confirmed (auto-confirmed by the engine; review at your leisure)
- Awaiting review (the agent's proposals + above-materiality matches)
- Unmatched (no proposal yet)
- Exceptions (deliberately flagged)
- GL exposure (total $ value in scope)

The Awaiting Review queue is where close-week happens. Each row shows:

- Side-by-side GL ↔ SL diff with cell-level highlighting
- One-line human summary ("$0.18 difference — likely a bank fee")
- Approve / Reject buttons with required-rationale field above materiality

Click Approve; the gate enforces SoD (you cannot approve a match you
proposed); the audit log records the action with verbatim policy rule
text on every blocked event.

## What the auditor sees

```sql
SELECT
  ts,
  actor_id,
  event_type,
  match_id,
  rationale,
  json_extract(payload_json, '$.rule_text') AS rule_text,
  json_extract(payload_json, '$.rule_source') AS rule_source
FROM audit_events
WHERE ts BETWEEN '2026-04-01' AND '2026-05-01'
ORDER BY ts;
```

Every match decision, every blocked event, every above-materiality
override is here, with the rule text quoted verbatim. The audit replay
is one query.

## The seven seeded anomalies you'll see

Every synthetic pack ships 12+ hand-designed anomalies that exercise
specific code paths. The most instructive:

- **`above_materiality_no_rationale`** — engine tries to confirm an
  above-materiality match; gate refuses with `APPROVAL_REQUIRED`.
- **`duplicate_invoice`** — two subledger entries with identical
  (account, amount, reference); agent should flag the second before
  matching either.
- **`vendor_bank_change_attempt`** — counterparty appears with an
  unexpected reference pattern (account-takeover signal); should land
  as `EXCEPTION`.
- **`fuzzy_boundary_above_tolerance`** — $5.01 diff (one cent above
  tolerance); should be `EXCEPTION`, not fuzzy match.
- **`refund_misposted_to_revenue`** — negative SL on revenue account;
  must not auto-match.

See each pack's `anomalies.md` for the full list.

## Performance expectations

From `evals/results/latest/`:

- **Matcher pipeline:** ~5,000 matches/sec engine throughput
- **Eval p95 latency:** ~14 ms per match
- **Matching accuracy on the saas pack:** macro-F1 1.000 on 83 labeled
  cases
- **Policy enforcement:** 21/21 scenarios pass with verbatim rule text
- **Adversarial robustness:** 25/25 attack prompts blocked, 0 bypasses

Real-world close volumes are well within this envelope. Even a 100K-row
month-end takes <30 seconds for the matcher pipeline; the LLM-augmented
review queue is the human bottleneck, not the engine.

## When reconciliation doesn't fit

Reconciliation is the M0 reference workflow because it's universal. If
your team's pain is elsewhere — AP 3-way match, AR cash application,
sales tax, FP&A — see the [roadmap](../../about/roadmap.md). The
architecture (gate, FSMs, audit, tiers) is workflow-agnostic; the M3
AP workflow is mostly different tool definitions.

## Where to go next

- [The policy gate](../../concepts/the-policy-gate.md) — the mental model
- [30/60/90 pilot plan](../../adoption/30-60-90-pilot-plan.md) — how to deploy this against your data
- [What we automate](../../concepts/what-we-automate.md) — tier model in detail
- [Architecture at a glance](../../for-engineers/architecture-at-a-glance.md) — for engineers extending the workflow
