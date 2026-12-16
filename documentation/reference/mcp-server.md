---
title: closegate MCP server reference — tools, annotations, prompts, resources, transports
description: What the closegate-engine MCP server exposes and how it behaves — tool tiers and annotations, prompts, JSON resources, the isError contract, stdio and streamable HTTP with bearer auth.
---

# MCP server reference

`closegate-engine` is an MCP server built on the official Python SDK (FastMCP). It
targets MCP protocol revision `2025-06-18` and later. Install and client configuration
(Claude Code, Claude Desktop, Cursor, VS Code, Smithery, HTTP, Docker) live in
[`mcp/README.md`](https://github.com/esploro-group/closegate/blob/main/mcp/README.md).

```sh
closegate-engine mcp inspect   # print everything below from the running code
```

## Server

| Field | Value |
|---|---|
| `serverInfo.name` | `closegate-engine` |
| `serverInfo.version` | the `closegate-engine` package version |
| Capabilities | tools, prompts, resources |
| Instructions | Returned on `initialize`: how identity works, what the tiers mean, and how to treat approval envelopes and errors. |
| Transports | `stdio`; streamable HTTP at `/mcp` with `/healthz` and the tool-call gate at `/gate/tool-call` |

## Identity

Identity is bound to the connection, never to tool arguments:

- **stdio:** `CLOSEGATE_ACTOR_ID` in the server's environment.
- **HTTP:** the `X-Actor-Id` request header.

Ids are `human:<id>`, `llm:<id>` or `engine:<id>`; the prefix sets the actor kind the
gate reasons about. No tool has an `actor_id` parameter (a test enforces this), so a
model cannot impersonate the human who has to approve its proposal.

## Tools

Every tool has a human `title`, MCP `annotations` and its automation tier in
`_meta["group.esploro.closegate/tier"]`.

| Tool | Title | Tier | Hints |
|---|---|---|---|
| `run_recon_pass` | Run reconciliation pass | T0 | |
| `propose_match` | Propose a GL/SL match | T0 | |
| `confirm_match` | Confirm a proposed match | T2 | destructive |
| `reject_match` | Reject a proposed match | T1 | |
| `flag_exception` | Flag an entry as an exception | T1 | |
| `investigate_exception` | Investigate an entry | T0 | read-only |
| `query_audit` | Query the audit log | T0 | read-only |
| `generate_close_summary` | Generate close summary | T0 | read-only |
| `escalate_match` | Escalate a match to a manager | T1 | |
| `list_pending_escalations` | List pending escalations | T0 | read-only |
| `resolve_escalation` | Resolve an escalation | T1 | |
| `ap_ingest_invoice` | Ingest a vendor invoice | T0 | idempotent |
| `ap_propose_invoice_coding` | Propose invoice GL coding | T0 | read-only |
| `ap_match_three_way` | Run AP three-way match | T0 | |
| `ap_confirm_invoice_coding` | Confirm invoice GL coding | T1 | idempotent |
| `ap_approve_invoice_for_payment` | Approve an invoice for payment | T2 | destructive |
| `ap_propose_payment_run` | Propose a payment run | T2 | destructive |
| `ap_approve_payment_run` | Approve a payment run | T2 | destructive |
| `ap_submit_payment_run` | Submit a payment run (irreversible) | T3 | destructive, open-world |

How the hints are derived (`closegate_engine/mcp_server/catalog.py`):

- **readOnlyHint** is true only for tools that write nothing. `run_recon_pass`,
  `propose_match` and `ap_match_three_way` are tier T0 but persist proposals, so they
  are not read-only.
- **destructiveHint** is true for T2 and T3 tools, the state changes a human approver
  is accountable for.
- **openWorldHint** is true only for `ap_submit_payment_run`, whose contract is
  hand-off to a bank or ACH rail.

Hints help clients decide when to ask the user. **They are not the control.** The
policy gate enforces SoD, materiality and HITL on the server whatever a client does with
them. For example, an `llm:` actor calling `ap_approve_invoice_for_payment` gets an
approval envelope whether or not the client asked the user first.

Every parameter has a description in the input schema. Parameters with a fixed set of
values advertise it as an `enum` (`match_type`, `resolution`). Per-tool parameters and
return shapes are documented in the [MCP tools reference](mcp-tools.md).

## Results: approvals are answers, errors are `isError`

There are three kinds of outcome:

1. **Success.** The structured result (`structuredContent`, mirrored as JSON text).
2. **Gate decision.** A normal result containing `requires_human_approval: true` and/or
   `policy_violation: {reason, rule_text, rule_source, ...}`. `rule_text` is the policy
   clause quoted verbatim, and `rule_source` is a JSON pointer into the policy file. This
   is the designed outcome, not a failure, and the server instructions tell the model to
   stop and hand the decision to a human.
3. **Tool error.** `isError: true` with `{"error": "...", "error_code": "..."}`, where
   `error_code` is one of `not_found`, `invalid_argument`, `invalid_state` or
   `sod_violation`. The model sees it and can correct the call. Clients that read the
   `error` key from `structuredContent` (the bundled agent and web workspace) keep
   working unchanged.

```json
{"isError": true,
 "structuredContent": {"error": "Entry not found: GL-NOPE", "error_code": "not_found"}}
```

## Prompts

User-selected workflow templates (slash commands in Claude Code, the prompt picker in
Claude Desktop and VS Code). Each one embeds the gate's ground rules.

| Prompt | Arguments | What it does |
|---|---|---|
| `close_reconciliation` | `account_code?` | Runs the matcher, triages exceptions, lists items needing a human, summarises. |
| `investigate_entry` | `entry_id` | Explains why an entry is unmatched and recommends one next step. |
| `review_escalations` | `approver?` | Tabulates the HITL queue without resolving anything. |
| `ap_invoice_review` | `invoice_id` | Runs the three-way match and explains the outcome and the approvals it needs. |

## Resources

All resources return `application/json`.

| URI | Content |
|---|---|
| `recon://status` | KPI snapshot: counts by state, exposure, oldest open exceptions |
| `recon://policy` | Parsed matching spec with the verbatim override policy and hard rules |
| `recon://entries`, `recon://entries/{offset}` | Entries (GL + SL), paginated |
| `recon://exceptions`, `recon://exceptions/{offset}` | Open exceptions, paginated |
| `recon://matches/{state}`, `recon://matches/{state}/{offset}` | Matches by state (`PROPOSED_MATCH`, `CONFIRMED`, `REJECTED`), paginated: follow `next_offset` |
| `recon://entry/{entry_id}`, `recon://match/{match_id}` | One entry or match |
| `recon://audit`, `recon://audit/match/{match_id}` | Recent audit events, or those for one match |
| `recon://kpi-history`, `recon://entities`, `recon://entity-overlap`, `recon://anomalies` | Period KPIs, entity registry, multi-timezone close overlap, anomaly signals |
| `ap://summary`, `ap://invoices`, `ap://invoice/{invoice_id}`, `ap://kpi-history` | AP three-way-match state |

## Transports

### stdio

```sh
CLOSEGATE_ACTOR_ID=human:you CLOSEGATE_DB_PATH=~/.closegate/recon.db \
  closegate-engine mcp serve --transport stdio
```

Only JSON-RPC goes to stdout; logs go to stderr. If `CLOSEGATE_DB_PATH` does not exist,
the server creates the schema, loads the seed directory and runs one recon pass as `engine:v1`
(`CLOSEGATE_MCP_AUTO_SEED=false` disables this). If `./seed` is absent, the demo data
bundled in the package is used. An existing database is never modified at startup.

### Streamable HTTP

```sh
CLOSEGATE_MCP_AUTH_TOKEN=... closegate-engine mcp serve --transport http --port 8001
```

| Setting | Effect |
|---|---|
| `CLOSEGATE_MCP_AUTH_TOKEN` | Every request except `/healthz` needs `Authorization: Bearer <token>`; otherwise `401` with `WWW-Authenticate: Bearer`. The bundled agent sends it when the same variable is set in its environment. |
| `CLOSEGATE_TOOL_GATE_MAP` | Tool-gate map for `POST /gate/tool-call`, the route the Claude Code and Codex hook asks before another MCP server's tool runs. Unset, every request there is denied. See [coding agents](../integrations/agent-harnesses.md#gate-other-mcp-tools-with-the-hook). |
| `CLOSEGATE_MCP_ALLOWED_HOSTS` | Extra `Host` values accepted by DNS-rebinding protection (localhost is always allowed), e.g. `engine:*` inside compose. |

The token authenticates the calling service, which then asserts the actor with
`X-Actor-Id`. For per-user authentication, put the engine behind your identity-aware
proxy (Cloudflare Access, oauth2-proxy, Pomerium) or run it on loopback next to the
agent service. Without a token, binding to a non-loopback address logs a warning.

## Tests that pin this contract

- `tests/test_mcp_server_quality.py`: titles, annotations versus tiers, schema
  descriptions, `isError` results, prompts, JSON resources, bearer auth, first-run
  bootstrap, and a real stdio launch from an empty directory.
- `tests/test_mcp_registry_manifest.py`: `mcp/server.json` versus the runtime tool list
  and tiers, plus the registry ownership markers.
- `tests/test_mcp_tools.py`, `tests/test_ap_mcp_tools.py`: tool behaviour and SoD.
