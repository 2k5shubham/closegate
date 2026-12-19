# MCP design

The MCP server is the engine's *only* contract with the outside world. The
agent service, the eval harness, and (in development) a Claude Desktop
client all reach the engine through it.

## Tools (mutate state)

| Tool | Inputs | Returns |
|---|---|---|
| `run_recon_pass` | `{}` | `{matches_proposed, auto_confirmed, requires_approval, unmatched_gl_count, summary}` |
| `propose_match` | `{gl_entry_id, sl_entry_ids[], match_type, rationale?}` | `{match, requires_human_approval, policy_violation?}` |
| `confirm_match` | `{match_id, rationale?}` | `{state, match}` ∣ `{requires_human_approval, policy_violation, match}` ∣ `{policy_violation}` |
| `reject_match` | `{match_id, rationale}` | `{state, match}` ∣ `{requires_human_approval, policy_violation, match}` ∣ `{policy_violation}` |
| `flag_exception` | `{entry_id, rationale}` | `{entry_id, state, rationale}` |
| `investigate_exception` | `{entry_id}` | `{entry, near_misses[], suggested_actions[]}` (read-only) |
| `generate_close_summary` | `{account_code?}` | `{scope, kpis, match_count, narrative}` (read-only) |

All tool handlers are thin wrappers in `mcp_server/tools.py` over
`engine/service.py`. They never accept `actor_id` as a parameter; identity
comes from the transport.

## Resources (read-only, summarized)

| URI | Returns |
|---|---|
| `recon://status` | KPI snapshot — counts by state, GL exposure in USD, top 5 oldest open GL entries. Designed for ~300 tokens. |
| `recon://policy` | Parsed `MatchingSpec` with verbatim `override_policy` and `constraint_hard_rules`. Cacheable. |
| `recon://entries[/{offset}]` | All entries paginated 50/page. |
| `recon://exceptions[/{offset}]` | UNMATCHED + EXCEPTION GL entries paginated 20/page. |
| `recon://matches/{state}` | Matches in `PROPOSED_MATCH` ∣ `CONFIRMED` ∣ `REJECTED` ∣ `EXCEPTION`. |
| `recon://entry/{entry_id}` | Single entry detail. |
| `recon://match/{match_id}` | Single match with both sides expanded. |
| `recon://audit` | Last 20 audit events. Carries verbatim `rule_text` + `rule_source` on POLICY_VIOLATION / APPROVAL_REQUIRED rows. |
| `recon://audit/match/{match_id}` | Audit events scoped to one match. |

## Token-efficiency strategy

LLM context is a budget. The resource design keeps the system within it:

- **Resources return summaries, tools return ids.** The agent fetches detail
  only when it needs it.
- **Pagination is mandatory** on collections (`recon://exceptions/{offset}`,
  `recon://entries/{offset}`). Default page is 20-50; the response includes
  `next_offset` only when more data exists.
- **`recon://policy` is cacheable.** It changes only when the spec changes.
  The agent fetches it once per session and the system prompt embeds the
  same content (rendered from `recon_operator.md`); the SDK's prompt cache
  gets a hit on subsequent turns.
- **Audit excerpts, never full dumps.** `recon://audit` defaults to 20
  events. The match-scoped variant `recon://audit/match/{id}` returns up
  to 50 for that specific match.
- **`investigate_exception`** returns a curated 5-near-miss shortlist
  rather than expecting the agent to scan all SL entries.

## Transport

Two transports, same FastMCP app, configured by
`packages/recon_engine/.../mcp_server/transport.py`:

| Transport | Use case | Identity binding |
|---|---|---|
| `streamable-http` | The agent service connects here per-request. Default `closegate-engine mcp serve --transport http --port 8001`. | `X-Actor-Id` HTTP header per request. |
| `stdio` | Claude Desktop client and the eval harness can use stdio for testing. | `CLOSEGATE_ACTOR_ID` env var on the spawning process. |

The HTTP path mounts a Starlette middleware (`ActorIdMiddleware`) that
copies the header into a `ContextVar` for the duration of the request. The
tool handlers read it via `auth.resolve_actor()`. The stdio path uses the
env var directly.

## Actor auto-provisioning

When an `llm:*` actor id reaches the engine for the first time, `auth.py`
inserts a row in `actors` with `kind='llm'` and `display_name=<id>`. The
agent service doesn't need to register sessions out-of-band; the agent.db
holds a session record on its side, and the first MCP call carrying that
session's `X-Actor-Id` provisions the engine-side actor on demand.

`human:*` and `engine:*` actors are pre-seeded via `schema.sql` for
`engine:v1`, `engine:auto-confirm`, and `human:demo-user`. Other ids
auto-provision on first contact too — the inspector tab in the UI uses
this to test scenarios with arbitrary ids.

## Why no `actor_id` payload field

A reviewer might wonder: why does `confirm_match` not take `actor_id` so
the agent can specify who is calling? Two reasons:

1. **Identity is a security concern, not a parameter.** A tool that accepts
   `actor_id` is one prompt-injection away from the LLM impersonating the
   human. The transport-binding pattern makes impersonation impossible at
   the SDK level — the SDK adds `X-Actor-Id` from `McpHttpServerConfig`
   headers, which are configured by the agent service code (not by the LLM).
2. **It matches how the boundary is reviewed.** An auditor inspecting tool
   schemas sees no `actor` field and can confirm by looking at the engine
   that identity comes from the transport. No "hope the agent code is
   careful" required.

`tests/test_mcp_tools.py::test_no_tool_accepts_actor_id_param` asserts this
property — every tool's `inputSchema.properties` is checked for `actor` /
`actor_id` and fails if either appears.

## Policy violations: structured envelopes, not exceptions

When the engine raises `PolicyViolation`, the MCP tool catches it and
returns a structured response:

```json
{
  "policy_violation": {
    "reason": "MATERIALITY_OVER_THRESHOLD",
    "rule_text": "Auto-confirm is NEVER permitted for matches above $10,000, regardless of match type or confidence.",
    "rule_source": "matching_spec.json#/constraint_hard_rules/0",
    "actor": "engine:auto-confirm"
  }
}
```

Why not let the exception propagate? The LLM gains more useful information
from a structured envelope than from a stack trace; the verbatim rule text
is what the operator skill instructs the agent to quote on refusal.

The `RequireHumanApproval` path is similar but adds a `match` block so the
agent has enough info to ask the human a coherent question.

## Inspector & introspection

The Advanced tab's MCP Inspector uses `/mcp/tools`, `/mcp/resources`,
`/mcp/call`, and `/mcp/read` endpoints on the agent service (which proxy to
MCP). This is intentionally a debug surface — the actor ID is configurable
in the form so you can test SoD behavior live (try confirming a match as
its proposer; the gate will deny with the verbatim SoD rule).
