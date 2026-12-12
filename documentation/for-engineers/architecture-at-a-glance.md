---
title: closegate architecture at a glance — engine, MCP, agent, web
description: 10-minute architecture overview for engineers integrating closegate. Topology, package boundaries, data flow, and pointers to the ADRs that explain why each decision was made.
---

# Architecture at a glance

<div class="answer-box" markdown>
**closegate is four packages** stitched together by MCP. The **engine**
(`closegate_engine`) holds the policy gate, audit log, and reconciliation
matchers. The **agent** (`closegate_agent`) hosts the LLM loop and HITL
surface. The **policy package** (`closegate_policy`) is the importable rule
evaluator. The **web** (Vue 3) is the reference workspace UI. Everything
state-changing flows through the engine's MCP tools. This page is the
10-minute version; deeper material lives in
[`docs/01-architecture.md`](https://github.com/esploro-group/closegate/blob/main/docs/01-architecture.md)
and the [ADRs](https://github.com/esploro-group/closegate/tree/main/docs/adr).
</div>

## Topology

```
   Vue 3 + Tailwind                  web/  ·  Vite dev :5173
        │ /api/*
        ▼
   FastAPI agent service             :8000  ·  packages/closegate_agent/
        │  (Claude Agent SDK; recon-operator skill rendered with verbatim
        │   policy text; sessions, chat, traces, pending_approvals)
        │  data/agent.db
        │
        │ MCP HTTP  X-Actor-Id: human:demo-user | llm:sess-xxx
        ▼
   Engine + MCP server               :8001  ·  packages/closegate_engine/
        │  Tools (7): run_recon_pass · propose · confirm · reject ·
        │  flag_exception · investigate_exception · close_summary
        │  Resources: recon://status · policy · entries · matches/{state} ·
        │  audit · entry/{id} · match/{id}
        │  Engine: matchers → pipeline → state machine → policy gate
        │  data/recon.db (audit_events append-only via SQLite triggers)
        ▼
```

## The four packages

| Package | Purpose | Pip-installable? |
|---|---|---|
| `closegate_policy` | Tier model, FSMs, money (Decimal + currency), calendar (timezone + business days), clock. The headline package. | **Yes** (alpha) |
| `closegate_engine` | Reconciliation matchers + MCP server + SQLite store + ingestion adapters. Depends on `closegate_policy`. | Yes |
| `closegate_agent` | FastAPI service + Claude Agent SDK loop + skill loader. Depends on `closegate_engine` over MCP HTTP (not Python imports). | Yes |
| `closegate` | Umbrella metapackage that pulls in all three. | Yes (post-M1.7) |

## The three architectural commitments

These are the non-negotiable invariants. They are tested; deviation is
treated as a bug.

### 1. The MCP server is a process boundary

The agent service has **no Python import path** into the engine. Every
read or write goes through MCP HTTP. Two SQLite databases are split by
ownership:

- `recon.db` — SOX-relevant book of record (entries, matches, audit_events)
- `agent.db` — orchestration metadata (sessions, chat history, traces, pending_approvals)

This means an engineer hardening security can isolate the engine on a
separate host without changing application code.
([ADR 0004](https://github.com/esploro-group/closegate/blob/main/docs/adr/0004-two-databases-mcp-boundary.md))

### 2. Identity is bound to the transport

Tools never accept `actor_id` as a parameter. The agent service sets
`X-Actor-Id` on the MCP client per request — chat turns use the LLM
session's actor (`llm:<session_id>`); modal-driven confirms use the
human actor (`human:<userid>`).

The LLM cannot impersonate the human. The HTTP transport sets the
header; the LLM has no tool that touches the transport.
([ADR 0003](https://github.com/esploro-group/closegate/blob/main/docs/adr/0003-llm-actor-identity.md))

### 3. One policy chokepoint

Every state mutation flows through `policy.gate(action, match, actor,
accounts, rationale)`. There is no second mutation API. Every blocked
event records the **verbatim policy rule text** and a JSON-pointer
source.

The gate reads its rules from `policy.yaml` at load time. The LLM has
no tool that writes to `policy.yaml`.
([ADR 0002](https://github.com/esploro-group/closegate/blob/main/docs/adr/0002-policy-chokepoint.md) ·
[ADR 0006](https://github.com/esploro-group/closegate/blob/main/docs/adr/0006-verbatim-spec-text.md))

## How to extend closegate (the developer hook table)

| Hook | Purpose | Where |
|---|---|---|
| `register_tool(tier, ...)` | Add a new MCP tool with a tier assignment | `closegate_policy.tiers` |
| `@register_tool(tier=Tier.T2, ...)` decorator | Tag a tool function so the gate routes it correctly | `closegate_engine.mcp_server.tools` is the canonical example |
| `IngestionAdapter` protocol | Add a data-source connector (CSV, ERP, internal API) | `closegate_engine.ingest.base` |
| `register_calendar(name, adapter)` | Add a new business calendar (industry-specific holidays, custom company calendar) | `closegate_policy.calendar` |
| `register_currency(code, exponent, ...)` | Add a non-ISO-4217 currency (new crypto asset, internal scrip) | `closegate_policy.money` |
| `StateMachine` declaration | Add a new lifecycle (e.g. AR cash app, payroll close) | `closegate_policy.fsm.base` — pattern in `closegate_policy.fsm.match` |
| `policy.yaml` field | Change tier routing, materiality, sensitive accounts without code | edit the file |
| Audit-event subscribers | React to gate decisions (alert / metric / sync) | `closegate_policy.audit.subscribe(...)` (M0.4 follow-up) |
| MCP server composition | Run closegate's MCP server alongside others | Standard MCP transport — point Claude Desktop / Cursor / OpenAI Apps SDK / Mastra at `http://127.0.0.1:8001/mcp` |

## Money + time + jurisdiction correctness

Three commitments enforced in code, not just documented:

### Decimal end-to-end

Pydantic models, SQLite TEXT storage, JSON-string wire format, matchers,
FX conversion — never `float`. The `closegate_policy.tests/conftest.py`
enables the `decimal.FloatOperation` trap so any accidental float
coercion fails the build.

```python
from closegate_policy.money import Money

# Construct from string — never from float
m = Money("21196.16", "USD")

# Arithmetic preserves full precision
total = Money("0.1", "USD") + Money("0.2", "USD")  # Decimal("0.3"), not 0.30000000000000004

# Round only at boundaries
m.quantize_to_currency()                  # ROUND_HALF_EVEN (GAAP)
m.quantize(0, mode="half_up")             # IRS Pub 17 convention
```

### Per-entity timezone + calendar

Each legal entity carries `(timezone, cutoff_time, calendar)`. closegate
ships calendar adapters for US Federal/NYSE/SIFMA, UK BACS, EU TARGET2,
JP, India.

```python
from closegate_policy.calendar import (
    EntityCalendarPolicy, Calendar, detect_close_overlap
)

us = EntityCalendarPolicy(
    entity_id="us-parent",
    timezone="America/New_York",
    cutoff_time="23:59",
    calendar=Calendar.US_FEDERAL,
)
de = EntityCalendarPolicy(
    entity_id="de-sub",
    timezone="Europe/Berlin",
    cutoff_time="23:59",
    calendar=Calendar.EU_TARGET2,
)
overlaps = detect_close_overlap([us, de], date(2026, 4, 30))
# Returns the timezone gap windows so the controller can decide how to bin transactions
```

### Single clock module

All time comparisons go through `closegate_policy.clock.gate_now_utc()`.
Tests override via `fake_now()`. Lint forbids `datetime.now()` outside
this module in finance code.

## The 7 MCP tools, by tier

```
T0:  run_recon_pass · propose_match · investigate_exception · generate_close_summary
T1:  reject_match · flag_exception
T2:  confirm_match
T3:  (none yet — propose_payment_run is T2, submit_payment_run is T3, both M3)
```

See `closegate_engine.mcp_server.tools` for the canonical
`@register_tool(...)` pattern.

## The 7 FSMs, at a glance

```
match           UNMATCHED → PROPOSED → CONFIRMED | REJECTED | EXCEPTION
approval        CREATED → PENDING → APPROVED | REJECTED | WITHDRAWN | EXPIRED
workflow_run    INITIATED → RUNNING → SUCCESS | FAILED | CANCELLED | TIMED_OUT
agent_session   STARTED → IN_TURN ↔ AWAITING_APPROVAL → COMPLETED | TIMED_OUT | ABORTED
ingestion_job   SCHEDULED → FETCHING → VALIDATING → IMPORTING → COMPLETED | PARTIAL | FAILED
exception       DETECTED → ASSIGNED → INVESTIGATING → RESOLVED | DISMISSED | ESCALATED
period_close    OPEN ↔ CLOSING ↔ CLOSED  (reopen is T3 dual-human)
```

Each is a declared `StateMachine` in `closegate_policy.fsm.*`. Tests
property-check invariants (no-leave-terminal, every transition has a
tier, no duplicate transition names).

## Where to go next

- [README installation](https://github.com/esploro-group/closegate/blob/main/README.md#quick-start) — `make install` flow
- [ROADMAP.md](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md) — what's shipping next
- [docs/01-architecture.md](https://github.com/esploro-group/closegate/blob/main/docs/01-architecture.md) — the long-form architecture treatment
- [docs/adr/](https://github.com/esploro-group/closegate/tree/main/docs/adr) — every architectural decision with rationale
- [Adding an ingestion adapter](adding-an-ingestion-adapter.md) — practical walkthrough
- [Concurrency model](concurrency-model.md) — locks, idempotency, outbox, recovery
- [Extending closegate](extending-closegate.md) — extension points overview
- [For AI architects](../for-ai-architects/index.md) — the same architecture, LLM-engineer flavor
