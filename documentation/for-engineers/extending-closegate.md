---
title: Extending closegate — the nine extension points
description: Taxonomy of every closegate extension point — MCP tools, matchers, workflows, adapters, calendars, currencies, FSMs, audit subscribers, and policy.yaml edits.
---

# Extending closegate

<div class="answer-box" markdown>
**closegate is small and opinionated — it extends in nine well-defined places, not anywhere.** The hooks are: `@register_tool` for MCP tools, `register_matcher` for the recon pipeline, `register_workflow` for top-level workflows, the `IngestionAdapter` Protocol for data sources, `register_calendar` and `register_currency` registries, `StateMachine` declarations for lifecycle FSMs, `audit.subscribe` for reacting to gate decisions, and direct edits to `policy.yaml` for tier routing and materiality changes without code.
</div>

This page lists every hook with its primary use case and a pointer to a worked example.

## The 9 extension points

| # | Hook | Primary use case | Worked example |
|---|---|---|---|
| 1 | `@register_tool(tier=...)` | Add a new MCP tool | [Add a tool](#1-add-a-new-mcp-tool) |
| 2 | `register_matcher(...)` | Add a deterministic matcher to the reconciliation pipeline | [Add a matcher](#2-add-a-new-matcher) |
| 3 | `register_workflow(...)` | Add a top-level workflow (AP, AR, etc.) | [Add a workflow](#3-add-a-new-workflow) (M3) |
| 4 | `IngestionAdapter` Protocol | Add a data source connector | [Adding an ingestion adapter](#4-add-a-new-ingestion-adapter) |
| 5 | `register_calendar(...)` | Add a business calendar | [Add a calendar](#5-add-a-new-business-calendar) |
| 6 | `register_currency(...)` | Add a currency (crypto, internal scrip) | [Add a currency](#6-add-a-new-currency) |
| 7 | `StateMachine` declaration | Add a lifecycle FSM | [Add an FSM](#7-add-a-new-state-machine) (M0.4 follow-up) |
| 8 | `audit.subscribe(...)` | React to gate decisions (Slack alert, metric, ETL) | [Subscribe to audit](#8-subscribe-to-audit-events) |
| 9 | Edit `policy.yaml` | Change tier routing, materiality, sensitivity without code | [Write a policy rule](../tutorials/write-your-first-policy-rule.md) |

## 1. Add a new MCP tool

The pattern from `closegate_engine.mcp_server.tools`:

```python
from closegate_policy.tiers import Tier, register_tool

@register_tool(
    tier=Tier.T1,
    idempotency_scope="(match_id, version)",
    description="Reverse a previously-confirmed match (rare, audit-flagged).",
    audit_template="reverse_match",
)
@app.tool()
def reverse_match(match_id: str, version: int, rationale: str) -> dict:
    actor = resolve_actor(settings)
    ...
    return {"state": "REJECTED", "match": ...}
```

Three things to do:

1. **Pick the right tier.** T0 if read-only or proposing only; T1 if
   reversible and below materiality; T2 if reversible and above; T3 if
   irreversible. When in doubt, T2 (fail-safe).
2. **Document the idempotency scope.** Which arg fields, together,
   form the dedup key. The gate uses this to suppress replays.
3. **Use `resolve_actor()` for identity.** Never accept `actor_id` as
   a tool parameter.

The `@app.tool()` decorator from FastMCP handles the actual MCP
registration; `@register_tool(...)` records the tier metadata in the
`closegate_policy` registry.

## 2. Add a new matcher

The pattern from `closegate_engine.engine.matchers`:

```python
from closegate_engine.config import MatchingSpec
from closegate_engine.domain.models import Entry, MatchProposal, MatchType
from closegate_policy.tiers import Tier
from decimal import Decimal


class MyCustomMatcher:
    name = "my_custom_match"
    tier = Tier.T2  # auto-confirm not allowed; goes to HITL

    def candidates(
        self,
        gl_entries: list[Entry],
        sl_entries: list[Entry],
        spec: MatchingSpec,
        fx_eur_usd: Decimal = Decimal("1.10"),
    ) -> list[MatchProposal]:
        proposals: list[MatchProposal] = []
        # ...your matching logic here...
        return proposals
```

Then add it to the pipeline in `engine/pipeline.py`:

```python
matchers = [ExactMatcher(), MultiToOneMatcher(), FuzzyMatcher(), MyCustomMatcher()]
```

Order matters — earlier matchers consume entries first. If your matcher
should run before fuzzy, insert it before `FuzzyMatcher()`.

## 3. Add a new workflow

(M3 — full pattern lands when AP 3-way match ships.)

A workflow is a directory under `workflows/<name>/` with:

- A `skill.md` describing the agent's role
- A set of MCP tools registered via `@register_tool`
- An optional FSM declaration if the workflow has its own lifecycle
- Eval fixtures under `eval/fixtures/<workflow>/`

The reconciliation workflow is the model — see
`workflows/reconciliation/` (TBD path; today it's spread across the
engine package).

## 4. Add a new ingestion adapter

See [Bring-your-own adapter](../integrations/bring-your-own.md) for the
escape hatch when your source has no off-the-shelf wrapper, and
[CSV + batch](../integrations/csv-and-batch.md) for the file-based
pattern.

For a real-vendor adapter (Stripe, NetSuite, etc.), implement the
`IngestionAdapter` Protocol in
`closegate_engine.ingest.<vendor>.py`:

```python
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

from closegate_engine.ingest.base import (
    AdapterHealth, IngestedEntry, Period, SourceKind,
)


class StripeAdapter:
    name = "stripe"
    source_kind = SourceKind.SUBLEDGER

    def __init__(self, api_key: str, account_id: str):
        self._client = stripe.Client(api_key)
        self._account_id = account_id

    def list_periods(self) -> list[Period]: ...

    def fetch_entries(
        self, period: Period, *, since: datetime | None = None
    ) -> Iterator[IngestedEntry]:
        for txn in self._client.balance_transactions.list(...):
            yield IngestedEntry(
                side="SL",
                entry_id=txn.id,
                source_adapter=self.name,
                source_id=txn.id,
                source_fingerprint=self.schema_fingerprint(),
                ingested_at_utc=datetime.now(UTC),
                # Decimal coercion via str() — never from float
                amount=Decimal(str(txn.amount)) / Decimal(100),  # cents → dollars
                currency=txn.currency.upper(),
                ts=datetime.fromtimestamp(txn.created, tz=UTC),
                ...
            )

    def health(self) -> AdapterHealth: ...

    def schema_fingerprint(self) -> str:
        return "stripe-balance-transactions/v1"
```

Pin the schema fingerprint and bump it whenever Stripe's response shape
changes in a way you care about. closegate refuses to ingest if the
fingerprint differs from the prior load.

## 5. Add a new business calendar

For an industry-specific calendar (factory close week, finance-team off-
cycle, custom holidays):

```python
from closegate_policy.calendar import register_calendar
from datetime import date


class MyCustomCalendar:
    name = "my-custom"

    def is_business_day(self, d: date) -> bool:
        # Weekends + Christmas closure week + factory shutdown
        if d.weekday() >= 5:
            return False
        if d.month == 12 and 24 <= d.day <= 31:
            return False
        if d.month == 7 and 1 <= d.day <= 7:    # company-wide first week of July
            return False
        return True

    def is_holiday(self, d: date) -> bool:
        return not self.is_business_day(d)


register_calendar("MY_CUSTOM", MyCustomCalendar())
```

Then in `policy.yaml`:

```yaml
entities:
  - entity_id: my-entity
    timezone: "America/New_York"
    cutoff_time: "23:59"
    calendar: "MY_CUSTOM"
    base_currency: "USD"
```

## 6. Add a new currency

For non-ISO-4217 currencies (new crypto assets, internal token):

```python
from closegate_policy.money import register_currency

register_currency(
    code="ARB",          # Arbitrum
    exponent=18,         # ETH-like 18 decimals
    kind="crypto",
    name="Arbitrum",
)

# Now Money accepts it
from closegate_policy.money import Money
m = Money("0.123456789012345678", "ARB")
m.quantize_to_currency()  # uses the registered exponent
```

ISO 4217 currencies (USD, EUR, etc.) are pre-registered; you only
register new codes.

## 7. Add a new state machine

(M0.4 follow-up — the `closegate_policy.fsm.base.StateMachine` pattern
is shipping; the integration with workflow auto-discovery is the
remaining piece.)

```python
from closegate_policy.fsm.base import StateMachine, Transition
from closegate_policy.tiers import Tier

MY_FSM = StateMachine(
    name="my_workflow",
    states=frozenset({"NEW", "PROCESSING", "DONE", "FAILED"}),
    terminal=frozenset({"DONE", "FAILED"}),
    transitions=[
        Transition("NEW", "PROCESSING", "start", tier=Tier.T0),
        Transition("PROCESSING", "DONE", "complete", tier=Tier.T1),
        Transition("PROCESSING", "FAILED", "fail", tier=Tier.T0, system_only=True),
    ],
)
```

Construction-time invariants run automatically. Property-based tests
(Hypothesis) ship for the seven built-in FSMs and are the recommended
pattern for verifying new ones.

## 8. Subscribe to audit events

For Slack alerts, metric emission, downstream-system sync:

```python
from closegate_policy.audit import AuditEvent, subscribe


@subscribe
def alert_on_violations(event: AuditEvent) -> None:
    if event.event_type == "POLICY_VIOLATION":
        send_slack(
            f"🚨 closegate violation: {event.rule_text}\n"
            f"actor: {event.actor_id}, match: {event.match_id}"
        )


@subscribe
def emit_metric(event: AuditEvent) -> None:
    statsd.incr(f"closegate.audit.{event.event_type.lower()}")
```

Subscriber failures are caught and logged but don't propagate — the
gate decision is never affected by a downstream side-effect failure.

The engine's `AuditRepo.write` writes to SQLite first; the subscriber
fires after the transaction commits. There is no path where a
subscriber can prevent an audit row from being written.

## 9. Edit `policy.yaml`

The non-code extension point. See the [tutorial: write your first
policy rule](../tutorials/write-your-first-policy-rule.md) and the
[`policy.yaml` reference](../reference/policy-yaml-reference.md).

## What's deliberately NOT extensible

- **The four tiers.** T0/T1/T2/T3 semantics are codified in
  `closegate_policy.tiers`. Override per-tier routing if needed; don't
  add a fifth tier.
- **The audit-event schema.** The `audit_events` table and its append-
  only triggers are the SOX-relevant book of record. Adding columns is
  fine; mutating existing rows is forbidden by SQLite trigger.
- **The gate's chokepoint structure.** Every state mutation must flow
  through `policy.gate(...)`. Workarounds defeat the framework's audit
  guarantees and will be rejected on PR review.
- **`actor_id` as a tool parameter.** The transport sets identity; tools
  do not accept it. This invariant is what prevents LLM impersonation
  attacks.

## Where to go next

- [Architecture at a glance](architecture-at-a-glance.md) — the diagram
- [The policy gate](../concepts/the-policy-gate.md) — the chokepoint
- [Tutorial: set up your first reconciliation](../tutorials/set-up-your-first-reconciliation.md) — start here if you haven't run the demo
