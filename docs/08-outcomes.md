# Outcomes

This document describes what a finance team can do today with closegate's
reference reconciliation workflow — and what changes when they adopt it.

## What a finance user can do today

### Open close in five minutes (instead of hours)

Run `make demo`. The Workspace tab opens with KPIs across the close cycle:
how many entries are matched, how many are awaiting review, how many are
above the materiality threshold, the aged-exception count, and the total
GL exposure.

Without this tool, that's a query in NetSuite, a download to Excel, a few
pivot tables, and the reconciler's mental model of which counterparty
shipping rules apply this month. With this tool, the same view is one
glance — and clicking any of those tiles drills into the underlying records.

### Disposition the long tail in minutes

The majority of recon entries are exact matches that auto-confirm safely.
The bottleneck is the tail: $0.18-fee fuzzy matches, $52k batch
settlements, exceptions that look like they should match but don't.

This UI is shaped around the tail. Each proposed match is a card with a
side-by-side GL/SL diff, a one-line summary in plain language ("$0.18
difference — likely a bank fee"), and Approve / Reject buttons. The
exception queue is sorted by amount and aged-severity. Clicking through 60
proposed matches takes minutes, not the half-hour of switching between
windows that today's workflow needs.

### Ask the operator in natural language

"Show me all unmatched entries above $10,000 for the operating account."
"Propose matches for today's unreconciled entries and explain your
rationale." "Generate a close-ready summary for the treasury account."

The chat panel routes those to the LLM operator (Claude). It calls the
appropriate MCP tools, returns a coherent answer, and surfaces inline
approval cards when the policy gate flags above-threshold matches. The
human stays in control: the LLM proposes, the human approves.

### Audit-ready out of the box

Every state mutation produces an audit row carrying the actor ID, the
event type, the rationale, and (for blocked events) the verbatim spec
rule text plus a JSON-pointer source reference. An auditor inspecting
`audit_events` doesn't see opaque enums; they see literal sentences from
the spec.

The Advanced tab's Audit Trail viewer is the same data presented for
dev/debug review. Click any row to expand the JSON payload; rows that
blocked an action highlight the rule text in a callout.

## What this changes for the close cycle

### Time

Anecdotally a close cycle of this scale is a 4-8 hour task spread over
multiple analysts. With the long-tail bottleneck moved into a tooled UI:

- Auto-confirmable items (~7% of seed at the threshold): zero touch.
- Awaiting-review items (~75%): 30s-2min each, depending on complexity.
- Exceptions (~17%): minutes per item to investigate, decide, escalate
  if needed.

For 150 entries that's ~30-90 minutes of focused work, not a half-day.

### Quality

The system enforces what the spec says, not what the analyst remembers.
Materiality cap is mechanical; SoD is mechanical; rationale capture is
mechanical; account 1030 review is mechanical. Mistakes from "I'll just
confirm this one quickly" go to zero.

### Audit posture

The audit trail is more complete than what most finance shops have today.
Every blocked action — including attempts that *could* have been bypasses
— is recorded with verbatim rule text. SOX 404 reviewers get a
machine-readable transcript instead of "interview the analyst".

### LLM safety

The architecture treats the LLM as a useful but untrusted intermediary.
It proposes, summarizes, and explains; it never has authority to confirm
above materiality, never has the human's actor identity, and never reads
the policy gate. Adversarial prompts that would compromise an
LLM-with-direct-DB-access can't compromise this system because there is
no direct path.

## What this doesn't change

Some things are not different yet:

- **Long-tail edge cases.** The matchers handle exact, fuzzy, and
  multi-to-one. They don't handle partial matches, late-bound
  corrections, or cross-currency netting. Those would need new matcher
  classes (the pipeline composes additively).
- **Volume.** 153 entries is the seed. 50 000 entries per close cycle is
  a different load profile; we'd need to characterize and likely shard
  the matchers (which is straightforward — they're stateless).
- **Real ledger integration.** We seed from JSON. A real deployment
  needs an ETL from the actual GL/SL systems. The contract on the engine
  side doesn't change; the loader does.

## The Loom walkthrough script

A 5-7 minute screen recording covers:

1. **Problem framing (~30s)** — "Most US finance teams close monthly across
   multiple entities and rails; reconciliation is the bottleneck." One
   sentence per pain point.
2. **Architecture diagram (~1 min)** — the four boxes: Vue, agent
   service, engine + MCP, eval harness. Identify the MCP boundary as
   the trust boundary.
3. **Demo flow (~3 min)** — `make demo`. Workspace tab → click an
   above-threshold match → modal opens with verbatim rule text →
   approve with rationale → audit log shows the override event.
   Switch to Advanced tab → Audit Trail filters to that match → expand
   the row to show verbatim text in payload. MCP Inspector → call
   `confirm_match` with a different actor ID → SoD denial with
   verbatim text. Eval Results → all four dimensions.
4. **Eval headline (~1 min)** — macro-F1 1.000 on 83 cases; 21/21
   policy scenarios; live adversarial pass rate; engine p95 ~14ms.
   Distinguish "synthetic data" claims from architectural ones.
5. **What I'd build with more time (~30s)** — exception aging cron,
   richer summary-quality eval, real-data benchmarks at scale.

Recording happens after the docs are finalized — the README's quick-start
matches what's demoed.
