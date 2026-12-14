---
title: Reasoning replay — what closegate records about an agent's decision
description: What closegate records today so an auditor can reconstruct why an AI agent's action was allowed, refused or sent to a human, and what is not recorded yet.
---

# Reasoning replay (what is recorded today)

<div class="answer-box" markdown>
**An auditor will ask: *"Why did the agent confirm this match?"*** closegate answers from two places. The engine's `audit_events` table records every confirm and reject decision: who acted, the state change, the rationale, and for a refusal or an approval request the verbatim rule text and its source. When the agent runs through the `closegate-agent` service, that service's own database also keeps the conversation, the tool calls and the model name for the session. closegate does **not** yet record the model version or a prompt hash on the audit row, and it cannot re-run a past decision; that work is tracked in [#21](https://github.com/esploro-group/closegate/issues/21).
</div>

This page describes what you can reconstruct today. For the SQL queries, see
[Audit trail](audit-trail.md). For the auditor-facing summary, see
[For auditors: control mapping](../for-auditors/control-mapping-detailed.md).

## What "glass-box" means here

A *black-box* AI decision is "the model said yes". You can't tell
whether the policy was followed.

closegate's answer is that the model never decides on its own. The
policy gate decides whether an action happens, and the gate is
deterministic code: given the same match, actor and policy, it returns
the same decision. So the part of the decision that matters to an
auditor, *why was this allowed?*, can be reconstructed from the audit
row and the policy in force at the time, without re-running the model.

## What is recorded

| What | Where | Recorded for |
|---|---|---|
| Who acted (`human:`, `engine:` or `llm:` actor id) | `audit_events.actor_id` (engine `recon.db`) | every audit row |
| What happened, and the state change | `event_type`, `before_state`, `after_state`, `match_id`, `entry_id` | every audit row |
| The rationale the actor gave | `audit_events.rationale` | when one was given |
| The rule that refused the action or sent it to a human, verbatim, and its source | `payload_json` keys `reason`, `rule_text`, `rule_source` | `POLICY_VIOLATION` and `APPROVAL_REQUIRED` rows |
| The human who approved | the `actor_id` of the later `MATCH_CONFIRMED` row | after a human confirms |
| The conversation and tool calls | `chat_messages` in the agent's `agent.db` | sessions run through `closegate-agent` only |
| The model name | `sessions.model` in `agent.db`; the session's LLM actor id is `llm:<session id>` | sessions run through `closegate-agent` only |

Not recorded today:

- The model version and a hash of the system prompt on the audit row.
  For other MCP clients (Claude Code, Cursor, an SDK you wrote) closegate
  sees only the actor id the client was started with.
- The `audit_events.session_id` column exists but the engine does not
  fill it.
- A snapshot of the data the agent saw. The audit row references entry
  and match ids; the entries themselves are in `recon.db`.

Recording the model, a prompt hash and the session id is planned in
[#21](https://github.com/esploro-group/closegate/issues/21).

## What you can reconstruct

### A specific match

```sql
SELECT
  ts, actor_id, event_type, before_state, after_state,
  json_extract(payload_json, '$.reason')      AS reason,
  json_extract(payload_json, '$.rule_text')   AS rule_text,
  json_extract(payload_json, '$.rule_source') AS rule_source,
  rationale
FROM audit_events
WHERE match_id = :match_id
ORDER BY id;
```

A typical history for an above-materiality match: `MATCH_PROPOSED` by
`engine:v1`; `APPROVAL_REQUIRED` by `engine:auto-confirm` with reason
`MATERIALITY_OVER_THRESHOLD` and the rule text; then `MATCH_CONFIRMED`
by a `human:` actor with their rationale. The same history is available
over MCP as `recon://audit/match/{match_id}`.

### An agent session (closegate-agent only)

The agent service keeps its own SQLite database (`agent.db`, separate
from the engine's `recon.db`):

```sql
-- which model the session used
SELECT id, human_actor_id, llm_actor_id, model, created_at
FROM sessions WHERE id = :session_id;

-- the conversation, including tool_use and tool_result messages
SELECT ts, role, content_json
FROM chat_messages WHERE session_id = :session_id
ORDER BY id;
```

The same data is served by the agent API at
`GET /sessions/{session_id}/messages` and `GET /sessions/{session_id}/traces`.
To join the two databases, match `audit_events.actor_id` against
`sessions.llm_actor_id`.

## What you cannot reconstruct

- **The model's output, again.** Nothing re-runs a past decision, and
  LLM output is not deterministic anyway. What you can check is that the
  gate's decision follows from the recorded inputs and the policy.
- **The policy text in force at the time, from the audit row alone.**
  Refusals carry the verbatim rule text; for allowed actions, look up
  the policy file's history in your version control at the row's `ts`.
- **Anything a custom tool fetched from outside closegate.**

## Why this matters for AI-risk-register answers

The standard question is: *"What stops the AI from making a decision
you can't explain?"*

1. **The gate decides.** The LLM proposes; the gate's rules apply
   regardless of what the LLM says, and refusals quote the rule.
2. **Every decision has a row.** Confirms, rejects, refusals and
   approval requests are appended to a table that rejects `UPDATE` and
   `DELETE`.
3. **Human overrides are attributed.** When a human confirms what the
   gate sent to them, the row carries their actor id and rationale.

Be precise with your auditor about the gaps listed above: today the
audit row does not say which model or prompt was involved.

## Where to go next

- [Audit trail](audit-trail.md) — the schema and sample queries
- [What we automate](what-we-automate.md) — the tier model
- [For auditors: control mapping](../for-auditors/control-mapping-detailed.md) — the auditor's view of the same evidence
- [HITL approvals](hitl-approvals.md) — what the human's rationale captures
