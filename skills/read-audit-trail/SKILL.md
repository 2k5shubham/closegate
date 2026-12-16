---
name: read-audit-trail
description: Read and explain closegate's append-only audit trail. Use when the user asks who did what, why an action was blocked or approved, what an agent attempted, for audit evidence of a match, payment or tool call, or for activity in a date range.
---

# Read the audit trail

Every decision the gate makes is a row in `audit_events`, which the database refuses to update or
delete. Answer audit questions from those rows only.

## Where to look

- `recon://audit`: the most recent events, with payloads. Start here for "what just happened".
- `recon://audit/match/{match_id}`: everything about one match.
- `query_audit`: filters by `since` / `until` (ISO-8601), `match_id`, `filter_actor_id`,
  `event_type` and `limit` (up to 500). `filter_actor_id` filters; it is not an identity claim.
- Event types you will see include `MATCH_PROPOSED`, `MATCH_CONFIRMED`, `MATCH_REJECTED`,
  `POLICY_VIOLATION`, `APPROVAL_REQUIRED`, `MATCH_ESCALATED` and, for calls gated by the hook,
  `TOOL_CALL_ALLOWED`, `TOOL_CALL_DENIED`, `TOOL_CALL_APPROVAL_REQUIRED` and `TOOL_CALL_APPROVED`
  (whose payload holds the request id, the tool name and arguments, and the rule).

## Workflow

1. Turn the question into filters (period, actor, match, event type) and run the narrowest query.
2. Report each relevant row with its `id`, `ts`, `actor_id`, `event_type` and the rule text or
   rationale it carries, quoted. Row ids are the evidence; always include them.
3. For a held tool call, connect the rows: the `TOOL_CALL_APPROVAL_REQUIRED` row (the request),
   the `TOOL_CALL_APPROVED` row (who approved and why) and the `TOOL_CALL_ALLOWED` row whose
   `approval_request_id` used it.
4. If the rows do not answer the question, say so. Do not infer events that are not in the log.

## Honesty

- The log shows the actor id the connection asserted. Today that id is configured, not
  authenticated per person (issues #54 and #55), so say "recorded as `human:alice`", not "Alice did".
- Decisions the hook made without reaching the gate (gate down, bad configuration) are not in this
  log; they are in the hook's local file. Mention that when the user asks about blocked tool calls.
- Never summarise counts or totals you did not compute from rows in this session.

Reference: [audit trail](https://github.com/esploro-group/closegate/blob/main/documentation/concepts/audit-trail.md),
[MCP server reference](https://github.com/esploro-group/closegate/blob/main/documentation/reference/mcp-server.md).
