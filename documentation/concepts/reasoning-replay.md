---
title: Reasoning replay — glass-box audit for closegate agents
description: How closegate captures model version, prompt hash, tool calls, and gate decisions so an auditor can reconstruct any AI-agent reconciliation decision three years later.
---

# Reasoning replay (glass-box audit)

<div class="answer-box" markdown>
**Three years from now, an external auditor will ask: *"Why did the agent confirm this match?"*** Glass-box reasoning replay is how closegate answers. Every decision captures the model version, prompt template hash, full tool-call sequence, the data the agent saw, every gate decision with verbatim rule text, and the human approver if HITL fired. All persisted in `audit_events.payload_json` keyed by `match_id` so a later observer can reconstruct the decision exactly.
</div>

This page is the why and how. For the SQL queries, see
[Audit trail](audit-trail.md). For the auditor-facing summary, see
[For auditors: control mapping](../for-auditors/control-mapping-detailed.md).

## What "glass-box" means

A *black-box* AI decision is "the model said yes". You can't reproduce
it; you can't explain it; you can't tell whether the policy was
followed. This is the AI-risk-register entry every CFO is being asked
about.

A *glass-box* decision is one where every input the model saw, every
prompt template that shaped its output, every tool call it made, and
every policy rule the gate applied is recorded in a way that lets a
later observer reconstruct the decision exactly.

closegate makes every decision glass-box by capturing:

1. **The model version** that made the decision (`CLOSEGATE_AGENT_MODEL`
   at decision-time)
2. **The prompt template hash** (sha256 of the rendered system prompt
   plus skill content)
3. **The tool call sequence** (every `propose_match`, `investigate_exception`,
   etc. with full args)
4. **The data the agent saw** (which entries, which near-misses, the
   verbatim spec text)
5. **The gate decisions** (every Allow / RequireHumanApproval / Deny
   with verbatim rule text)
6. **The human approver** (when HITL fired, who approved + their
   rationale)

All persisted in `audit_events.payload_json` keyed by `match_id`.

## What you can replay

### A specific match

```sql
SELECT
  ts, actor_id, event_type,
  json_extract(payload_json, '$.model') AS model,
  json_extract(payload_json, '$.prompt_template_hash') AS prompt_hash,
  json_extract(payload_json, '$.rule_text') AS rule_text,
  json_extract(payload_json, '$.amount_usd') AS amount,
  rationale
FROM audit_events
WHERE match_id = 'MATCH-2026-04-0042'
ORDER BY id;
```

You'll see:

```
2026-04-30 09:14 | engine:v1     | MATCH_PROPOSED   | -                       | -        | -            | 26106.97 | -
2026-04-30 09:31 | llm:s-abc123  | MATCH_PROPOSED   | claude-sonnet-4-6       | sha256:.. | -            | 26106.97 | "Stripe payout; $0.18 likely processing fee"
2026-04-30 09:31 | llm:s-abc123  | APPROVAL_REQUIRED| claude-sonnet-4-6       | sha256:.. | "LLM-prop... | 26106.97 | -
2026-04-30 09:42 | human:alice   | APPROVAL_GRANTED | -                       | -        | -            | 26106.97 | "Bank fee variance, normal"
2026-04-30 09:42 | human:alice   | MATCH_CONFIRMED  | -                       | -        | -            | 26106.97 | "Bank fee variance, normal"
```

Five rows tell the full story: the engine proposed, the LLM
proposed (different match-type or override), the gate flagged for
HITL, alice approved, the match confirmed.

### An agent session

The `agent.db` (separate from `recon.db`) stores per-session traces:

```sql
SELECT
  ts, role, content_summary
FROM session_traces
WHERE session_id = 's-abc123'
ORDER BY ts;
```

Reconstructs the conversation: user's questions, agent's responses,
tool calls, tool returns. The session ID is a ULID; the agent records
it in every audit row's `session_id` field so you can cross-reference
recon.db ↔ agent.db.

### A "what if" replay

The M2 UX upgrade adds a one-click "rerun this with the current model"
that:

1. Reconstructs the exact prompt + data the original agent saw
2. Sends it to the current pinned model
3. Diffs the new agent's proposed actions against the original
4. Surfaces the diff in the audit-replay drawer

This catches model-version regressions before deployment. The
underlying primitives (prompt template hash + frozen-data-snapshot
references) ship today; the UI ships in M2.

## What you cannot replay

Be honest about the limits:

- **Stochastic LLM output.** Same prompt + same model can still produce
  different outputs (temperature > 0). The replay produces *a* plausible
  agent path, not *the* one. For deterministic-replay forensics, set
  temperature to 0 in your model config.
- **External data that's since changed.** If the agent fetched a
  vendor's website mid-decision (closegate doesn't, but a custom tool
  might), the page may have changed. Audit captures the request +
  timestamp; reproduction depends on the upstream's stability.
- **System time.** closegate uses `gate_now_utc()` (one snapshot per
  transaction) and records it in audit. Replay reads the recorded
  time, not the real one.

## Why this matters for AI-risk-register answers

The standard AI-risk question is: *"What stops the AI from making a
decision you can't explain?"*

closegate's answer:

1. **The gate decides.** The LLM proposes; the gate rules apply
   regardless of what the LLM says. The "explanation" of *why* an
   action was allowed is the verbatim rule text + the gate's logic
   path.
2. **Every input is recorded.** The prompt the model saw is hashed
   and stored. The tools it called are logged. The data it operated
   on is referenced (entry IDs, period). You can reconstruct the
   inputs even if the output is stochastic.
3. **Human override is tracked.** When a human approves, both the
   human's reasoning and the original agent's reasoning are in the
   audit row. There's no "the AI did it" — there's "the AI proposed
   X with reasoning Y; alice approved with rationale Z".

This isn't theoretical safety — it's the actual SOC 2 / NIST AI RMF
control evidence your CISO and external auditor expect.

## Where to go next

- [Audit trail](audit-trail.md) — the schema + sample queries
- [What we automate](what-we-automate.md) — the tier model that
  determines when reasoning replay matters most
- [For auditors: control mapping](../for-auditors/control-mapping-detailed.md) — the auditor's view of the same evidence
- [HITL approvals](hitl-approvals.md) — what the human's
  rationale captures
