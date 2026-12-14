# closegate-policy — open-source policy gate for finance AI agents

[![PyPI](https://img.shields.io/pypi/v/closegate-policy.svg)](https://pypi.org/project/closegate-policy/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://pypi.org/project/closegate-policy/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/esploro-group/closegate/blob/main/LICENSE)
[![Docs](https://img.shields.io/badge/docs-docs.esploro.group-blue.svg)](https://docs.esploro.group/closegate/)

**`closegate-policy` is the standalone Python policy gate that goes between an LLM (Claude, GPT-4, Gemini, …) and your accounting systems.** It enforces segregation of duties (SoD), materiality thresholds, sensitive-account routing, and the verbatim audit-log clause text that an external auditor can replay — as a pure function with no I/O, no servers, and no required framework.

It's the [closegate](https://github.com/esploro-group/closegate) chokepoint primitive, packaged for use **without** the recon engine, the MCP server, or the FastAPI agent loop. Wrap it around any tool call.

## Install

`closegate-policy` is not on PyPI yet (it ships with the 0.1.1 release, [#3](https://github.com/esploro-group/closegate/issues/3)). Until
then, install it from GitHub:

```sh
pip install "closegate-policy @ git+https://github.com/esploro-group/closegate#subdirectory=packages/closegate_policy"
```

After the release, `pip install closegate-policy` works.

Python 3.12+. Dependencies are intentionally narrow — `pydantic`, `py-moneyed`, `babel`, `holidays`, `pandas-market-calendars`, `pyyaml`. No transitive heavyweights, no FastAPI, no MCP runtime, no Claude SDK.

## What `closegate-policy` does

Every state-changing action by an AI agent flows through one transactional gate that enforces:

- **NIST AI RMF tier routing** — every tool call is tagged T0 (read-only) · T1 (reversible) · T2 (reversible above materiality / sensitive-account) · T3 (irreversible). The gate routes by tier automatically.
- **Segregation of Duties (SoD)** — proposer ≠ confirmer. Defense-in-depth against same-actor confirms and `source=llm + actor.kind=llm` impersonation.
- **Materiality thresholds** — global threshold + per-entity overrides (US parent $10K, JP sub ¥1M, IN sub ₹500K). Above-threshold confirms by `engine` actors route to human-in-the-loop (HITL); `llm` actors are not routed yet ([#2](https://github.com/esploro-group/closegate/issues/2)).
- **Sensitive accounts** — `always_human_accounts` (cash, legal accruals, intercompany clearing) force HITL regardless of materiality.
- **Verbatim policy clause text** — every blocked event carries the rule's exact wording and a JSON-pointer into your `policy.yaml`. Auditors quote this verbatim.
- **Per-actor identity** — `human:<id>` / `engine:<id>` / `llm:<id>` are distinguishable types. LLMs cannot impersonate humans.

It also ships the **money + time correctness layer** that any Python finance code can use independently:

- `closegate_policy.money` — Decimal-only `Money` + `Currency` types (ISO 4217 + crypto registry), `ROUND_HALF_EVEN` default (GAAP-aligned, banker's rounding), `ROUND_HALF_UP` adapter for IRS reports, per-currency precision (USD=2, JPY=0, KWD=3, BTC=8, ETH=18, USDC=6).
- `closegate_policy.calendar` — per-entity business-day calendar with adapters for **EU TARGET2, UK BACS, US Federal, US NYSE, US SIFMA, Japan BoJ, Australia ASX, Canada TSX, India NSE/BSE**, plus civil-day calendars for any ISO 3166-1 country via the `holidays` library.
- `closegate_policy.clock` — single `gate_now_utc()` source for production; `fake_now()` context manager for deterministic tests.
- `closegate_policy.fx` — `FxRateAdapter` Protocol + registry. Three adapters ship (`fixed`, `ecb_daily`, `open_exchange_rates`); register your own (Bloomberg, Reuters, in-house feed) via `register_fx_adapter`.
- `closegate_policy.intercompany` — `IntercompanyMatcher` Protocol + registry (`NoOpMatcher`, `AccountCodePairMatcher` for 1500-X ↔ 2500-X, `JsonRulesMatcher`).
- `closegate_policy.fsm` — 7 declarative state machines (match, approval, workflow_run, agent_session, ingestion_job, exception, period_close) with `StateMachine` / `Transition` / `Invariant` primitives.

## Quick start — the gate in 30 lines

```python
from decimal import Decimal
from closegate_policy.gate import (
    Action, ActorContext, MatchContext, PolicyConfig,
    Allow, RequireHumanApproval, Deny,
    evaluate,
)

config = PolicyConfig(
    materiality_threshold_usd=Decimal("10000"),
    always_human_accounts=frozenset({"1000", "2000-LEGAL"}),   # cash, legal accruals
    no_auto_confirm_match_types=frozenset({"fuzzy_match"}),
    clauses={...},                          # PolicyReason → verbatim text from your policy.yaml
    strategy_clauses_by_match_type={...},
)

decision = evaluate(
    action=Action.CONFIRM,
    match=MatchContext(
        match_id="m-1",
        state="PROPOSED_MATCH",
        proposed_by="llm:claude-sonnet-4-6",
        source="llm",
        match_type="exact_match",
        amount_usd=Decimal("15000"),
        entity_id="us-parent",
    ),
    actor=ActorContext(id="engine:autoconfirm", kind="engine"),
    match_account_codes={"5000-COGS"},
    rationale=None,
    config=config,
)

match decision:
    case Allow():
        ...                                  # mutate state, write audit, ship
    case RequireHumanApproval(clause):
        ...                                  # surface an approval envelope with clause.text
    case Deny(clause):
        ...                                  # raise PolicyViolation; write POLICY_VIOLATION audit row
```

The gate never touches I/O. You decide:

- where the approval envelope goes — Slack, web inbox, a pager, email
- where the `Deny` event is persisted — SQLite, Postgres, S3
- whose identity counts as `human` — your IdP, your CODEOWNERS, your on-call rota
- how `policy.yaml` is loaded — file, secrets manager, config service

## Money + time, standalone

Don't need the gate? The money + calendar + clock primitives are independently importable:

```python
from closegate_policy.money import Money, Currency
from closegate_policy.calendar import Calendar
from closegate_policy.clock import gate_now_utc, fake_now

# Decimal-end-to-end arithmetic, ROUND_HALF_EVEN at boundaries (GAAP), ROUND_HALF_UP for IRS
total = Money("123.45", Currency.USD) + Money("0.005", Currency.USD)

# Business-day calendars: EU TARGET2 (with computed Easter), UK BACS, US NYSE/SIFMA/Federal,
# Japan BoJ, Australia ASX, Canada TSX, India NSE/BSE, plus civil calendars for any ISO country
cal = Calendar.EU_TARGET2
next_open = cal.next_business_day(some_date)

# Single clock — production uses gate_now_utc(); tests override via fake_now()
with fake_now("2026-06-01T12:00:00Z"):
    ...
```

Tests run with the `decimal.FloatOperation` trap so any accidental float coercion fails the build.

## Extensible adapters — Protocol + registry, not config

FX rate providers and intercompany matchers ship as `typing.Protocol` types with a process-wide registry. Register your in-house adapter without forking:

```python
from closegate_policy.fx import FxRateAdapter, register_fx_adapter
from closegate_policy.intercompany import IntercompanyMatcher, register_ic_matcher

class BloombergFxAdapter:
    name = "bloomberg-fx"
    def rate(self, base, quote, as_of):
        ...   # return FxRate(rate=Decimal(...), source=self.name, as_of=...)

register_fx_adapter("bloomberg", BloombergFxAdapter())
# Then: CLOSEGATE_FX_ADAPTER=bloomberg in env, or get_fx_adapter("bloomberg") in code

class HoldcoMatcher:
    name = "holdco-3000-pair"
    def match(self, gl_entries, sl_entries):
        ...

register_ic_matcher("holdco", HoldcoMatcher())
```

## Frequently asked questions

### What is `closegate-policy`?

`closegate-policy` is an **open-source policy gate for finance AI agents** — a Python library that enforces segregation of duties (SoD), materiality thresholds, NIST AI RMF tier routing, and verbatim audit-clause attribution, as a pure function with no I/O. It's the chokepoint primitive of the larger [closegate](https://github.com/esploro-group/closegate) framework, packaged for standalone use.

### How is `closegate-policy` different from a generic agent-guardrail library?

Generic guardrail libraries (Guardrails AI, NeMo Guardrails, etc.) target prompt validation, PII redaction, and output schemas. `closegate-policy` targets **finance-domain controls** — SoD, materiality, sensitive accounts, audit-log clause attribution — that map to specific compliance frameworks (SOX 404, SOC 2 CC6.x, NIST AI RMF Agentic Profile, PCAOB AS 1215). It's the layer your auditor cares about, not the layer your LLM's prompt-injection scanner cares about.

### Do I need an MCP server or a Vue UI to use this?

No. `closegate-policy` is a Python library. Import `evaluate`, call it, pattern-match on the decision. The MCP server (`closegate-engine`), the FastAPI agent loop (`closegate-agent`), and the Vue workspace UI are **optional** higher layers that build on this package.

### Which LLMs and agent frameworks does this work with?

Any. The gate is LLM-agnostic — `MatchContext.proposed_by` is just a string. Use it with Claude (Anthropic SDK, Claude Agent SDK), GPT-4 (OpenAI SDK), Gemini, Llama, OSS models, LangGraph, Mastra, Inngest, custom agent loops, raw tool-calling APIs.

### Is `closegate-policy` SOX / SOC 2 compliant?

Compliance is a property of your **deployment** (your `policy.yaml`, your actor identities, your retention policy), not a library on its own. The full closegate framework ships **control mappings** for SOX 404, SOC 2 Trust Services Criteria, NIST AI RMF Agentic Profile, PCAOB AS 1215, EU GDPR Article 22, and state sales-tax rounding rules — see [`COMPLIANCE.md`](https://github.com/esploro-group/closegate/blob/main/COMPLIANCE.md) for `file.py:line`-precise citations behind each claim.

### What does the policy.yaml file look like?

11 executable starter `policy.yaml` libraries cover **US (SOX + GAAP), UK (FRS 102 / IFRS / BACS), EU (IFRS / TARGET2 / VAT OSS / GDPR), Japan (J-GAAP / JPY 0-decimal), India (Ind-AS / NSE / INR), Australia (AASB / ASX), Canada (ASPE/IFRS / TSX)**, plus three vertical templates (SaaS, fintech, holdco). See [`docs.esploro.group/closegate/policy-library`](https://docs.esploro.group/closegate/policy-library/).

### Is this production-ready?

**Status: alpha.** 986 passing tests across the workspace; pre-1.0 means `0.x.y` minor releases may contain breaking changes. [Pin tight](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md#versioning-policy-pre-10) (`closegate-policy==0.1.0`, not `>=0.1`) until 1.0.

## Related packages

| Package | Role |
|---|---|
| **[`closegate-policy`](https://pypi.org/project/closegate-policy/)** | The standalone policy gate primitive (this package). |
| [`closegate-engine`](https://pypi.org/project/closegate-engine/) | Reconciliation engine + MCP server. 19 tools for `run_recon_pass`, AP 3-way match, `ap_submit_payment_run`, `query_audit`. Drops into Claude Desktop / Cursor / OpenAI Apps SDK. |
| [`closegate-agent`](https://pypi.org/project/closegate-agent/) | FastAPI + Claude Agent SDK service + OIDC SSO (Entra ID / Okta / Google Workspace / Cloudflare Access). |
| [`closegate`](https://pypi.org/project/closegate/) | Umbrella metapackage — installs all three siblings together. |

## Links

- **Documentation** — [docs.esploro.group/closegate/](https://docs.esploro.group/closegate/)
- **Source** — [github.com/esploro-group/closegate](https://github.com/esploro-group/closegate)
- **Changelog** — [CHANGELOG.md](https://github.com/esploro-group/closegate/blob/main/CHANGELOG.md)
- **Security** — [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md)
- **Roadmap** — [ROADMAP.md](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md)

License: **Apache-2.0**.

## Part of Esploro

`closegate` is built by **[Esploro](https://www.esploro.group)**, which does evidence-first investment research and open-sources the tools it builds to do it.

| Project | Description |
| --- | --- |
| [sigc](https://github.com/esploro-group/sigc) | The quant's compiler: write an alpha idea once, then backtest it and run it in production. |
| [bondfoundry](https://github.com/esploro-group/bondfoundry) | AI assistant for the buy-side fixed-income desk; reference implementation of FINOS AIGF v2.0. |
