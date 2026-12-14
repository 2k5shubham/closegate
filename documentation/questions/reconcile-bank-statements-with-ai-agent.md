---
title: How do I reconcile bank statements with an AI agent?
description: Reconcile bank statements with an AI agent in three steps — deterministic matching for the easy cases, LLM-driven investigation for exceptions, HITL approval for material confirmations. closegate ships all three with an MCP server.
schema_type: FAQPage
faq:
  - question: How do I reconcile bank statements with an AI agent?
    answer: Three layers — (1) a deterministic matcher proposes exact / fuzzy / multi-to-one matches across GL and bank-side entries, (2) an LLM investigates the leftover exceptions using context the engine surfaces, (3) above-materiality confirmations route to a human approver via a HITL envelope. closegate ships all three behind an MCP server, with audit-log replay so the auditor can reconstruct every match six months later.
---

# How do I reconcile bank statements with an AI agent?

<div class="answer-box" markdown>
**Three layers.** (1) A **deterministic matcher** proposes exact, fuzzy,
and multi-to-one matches across GL and bank-side entries. (2) An **LLM
agent** investigates the leftover exceptions using context the engine
surfaces. (3) Above-materiality confirmations route to a **human
approver** via a HITL envelope. closegate ships all three behind an MCP
server, with audit-log replay so an auditor can reconstruct every match
six months later.
</div>

## Why three layers, not just "throw it at the LLM"

LLMs are great at narrative reasoning ("this $497 charge looks like the
$500 invoice with a $3 wire fee"). They're terrible at exact arithmetic at
scale and they hallucinate confidence. The right split:

- **80–90% of matches** are mechanically exact or near-exact — same
  reference, same currency, amount within tolerance. The deterministic
  matcher handles those in ~50ms on the SaaS seed pack. No LLM call needed.
- **10–20% are exceptions** — missing reference, amount drift, multi-to-one
  splits, currency mismatches. The LLM is good at proposing what these
  *might* be.
- **The expensive cases** (above materiality, unfamiliar counterparty,
  vendor-bank-change) route to a human via HITL.

This is what closegate's reference reconciliation workflow encodes.

## The end-to-end flow

```text
                         ┌──── deterministic matcher (exact, fuzzy, multi-to-one)
                         │       proposes 80-90% of matches in ~50ms
ingest GL + bank ────▶ run_recon_pass
                         │       leftover ⇒ UNMATCHED / EXCEPTION
                         ▼
                    LLM agent investigates exceptions
                         │       proposes matches with rationale
                         ▼
                    above materiality?
                       /        \
                      no         yes
                      │          │
                      ▼          ▼
              auto-confirm    HITL approver
              (engine actor) (distinct human; SoD)
                      │          │
                      ▼          ▼
                  audit log records both
```

Each arrow is a tier-routed MCP tool call. The full tool list:
[MCP tools reference](../reference/mcp-tools.md).

## What the LLM sees

The agent never sees raw account numbers, customer PII, or unbounded ledgers.
The engine surfaces curated context:

- For an unmatched GL entry: the entry's amount, currency, posting date,
  reference; plus the top-K near-misses from the bank side (engine pre-filters).
- For a candidate match: the match's amount diff, currency, both reference
  strings, both counterparty fields.

This bounds the prompt-injection surface (see [prompt-injection risks](prompt-injection-risks-in-finance-ai-agents.md))
and keeps token costs sane.

## What gets audited

Every match — whether deterministic, LLM-proposed, or HITL-confirmed —
generates an `audit_events` row capturing:

- `actor_id` (which deterministic engine version, which LLM session, which human)
- `event_type` (`MATCH_PROPOSED`, `MATCH_CONFIRMED`, `MATCH_REJECTED`)
- `rationale` (the verbatim text, including the LLM's natural-language reasoning)
- `payload_json` (for refusals and approval requests, the verbatim rule text and its source)

An auditor can review any decision via the `query_audit` MCP tool. See
[reasoning replay](../concepts/reasoning-replay.md).

## Time + cost on the reference pack

On the SaaS seed (153 GL + 157 SL entries, M3 alpha):

| Phase | Time | Cost |
|---|---|---|
| Deterministic matcher | ~50ms | $0 |
| LLM investigation (~15 exceptions) | ~30–60s with Claude Sonnet 4.6 | ~$0.30 in tokens |
| HITL approvals (typically 3-5/close) | minutes of human time | salary |

Your numbers depend on data shape; the [latency dimension](../for-ai-architects/eval-harness.md)
of the eval harness will tell you yours.

## Quickstart

See the [reconciliation walkthrough](../workflows/reconciliation/walkthrough.md)
for the step-by-step on the bundled SaaS pack. Then swap the seed for a
real bank feed via [vendor adapters](../integrations/overview.md) (Plaid,
Mercury, Stripe).

## Related

- [Reconciliation workflow overview](../workflows/reconciliation/overview.md)
- [Set up your first reconciliation](../tutorials/set-up-your-first-reconciliation.md)
- [Open-source reconciliation MCP server](open-source-reconciliation-mcp-server.md)
- [Integrate Claude with NetSuite](integrate-claude-with-netsuite-for-close.md)
