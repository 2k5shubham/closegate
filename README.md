# closegate

**The policy chokepoint for finance AI agents.**

`closegate` is an open-source reference architecture for finance teams who want
to put AI agents in front of their close, reconciliation, and AP/AR workflows
*without* losing the controls their auditors depend on. Every funded vendor in
the space (BlackLine, FloQast, Numeric, Ramp, Brex, Vic.ai, AppZen, Tabs,
Tesorio, Trullion) shipped "agentic" products in 2025–2026. Every one of them
keeps the **policy gate** — the chokepoint that enforces SoD, materiality, HITL,
and a tamper-evident audit log — closed-source. closegate ships it openly so
finance teams can build their own agents and pilot them safely against real
policies.

> **Status:** alpha. The reconciliation reference workflow is end-to-end
> functional with 249 passing tests; the policy + money + calendar + FSM
> primitives ship as `pip install closegate-policy`; the docs site
> (`documentation/`) and v1.0 release land in subsequent milestones (see
> [ROADMAP.md](./ROADMAP.md)).

---

## Why this exists

Finance teams in 2026 face a contradiction. The pressure to put AI agents in
front of close, reconciliation, and AP cycles is real — Gartner says 2026 CFO
priorities are dominated by AI talent acquisition. But the agents that
actually *act* on financial systems need governance that the audit profession
recognises: per-agent identity, segregation of duties, materiality thresholds,
mandatory human-in-the-loop on irreversible actions, and a hash-chained audit
log that an external auditor can replay.

Commercial vendors solve this privately and won't share the architecture
— it's their compliance moat. There's no neutral OSS reference for "how to
put an AI agent in your finance stack and survive the audit." closegate is
that reference.

## The four pillars

| Pillar | What it is | Where it lives |
|---|---|---|
| **Policy gate** | Single chokepoint every state-changing tool call passes through. Tier-routes by reversibility (T0 read-only, T1 reversible, T2 reversible+above-materiality requires HITL, T3 irreversible requires dual-HITL). | `packages/closegate_policy/` |
| **Audit log** | Append-only SQLite table with `BEFORE UPDATE`/`BEFORE DELETE` triggers. Every gate decision records the verbatim policy rule + JSON-pointer source. | `packages/closegate_engine/.../store/` |
| **HITL approval envelopes** | LLM proposes, human confirms via a different actor identity. SoD enforced server-side. | `packages/closegate_agent/` |
| **Eval harness** | Four dimensions: matching accuracy, policy enforcement, adversarial robustness, latency. Continuous evaluation as a SOC 2 monitoring control. | `eval/` |

## Quick start

```sh
# 1. Install
make install
cp .env.example .env       # edit .env; set ANTHROPIC_API_KEY=sk-ant-...

# 2. Seed and validate
make seed                  # loads 153 entries from seed/*.json into data/recon.db
make validate              # asserts schema, append-only triggers, spec parses

# 3. Tests
make test                  # 249 passing, 1 skipped

# 4. Local demo (Workspace + Advanced UI, full agent loop)
make demo                  # opens http://127.0.0.1:5173

# 5. Evaluation harness
make eval                  # 4 dimensions; report at evals/results/latest/report.md
```

You need: Python 3.12, [`uv`](https://docs.astral.sh/uv/), Node 20+, and an
`ANTHROPIC_API_KEY`. `make demo` starts three processes — engine MCP server on
`:8001`, agent service on `:8000`, Vue dev server on `:5173`. If port 8000 is
taken, set `CLOSEGATE_AGENT_PORT=8002` and `VITE_AGENT_PORT=8002`.

## Synthetic seed packs

closegate ships four deterministically-generated synthetic data packs so you
can pilot against a company persona that resembles your own without exposing
real financial data:

```sh
python -m seeds.generator --pack saas --seed 42       # B2B SaaS (Northwind Software)
python -m seeds.generator --pack acme --seed 42       # Generic mid-market (Acme Corp)
python -m seeds.generator --pack holdco --seed 42     # 3-entity holdco (Pinecrest US/UK/DE)
python -m seeds.generator --pack fintech --seed 42    # Payments processor (Lumen Pay)
```

Each pack outputs GL + SL entries, a `policy.yaml`-shaped `matching_spec.json`,
chart of accounts, entity-level timezone+calendar policy, and 12 hand-designed
adversarial anomalies (above-materiality matches, vendor bank-change attempts,
fat-finger amounts, multi-tz close-window overlaps, etc.). All amounts are
written as JSON strings and parsed via `decimal.Decimal` end-to-end — never
float.

## Money + time + jurisdiction correctness

`closegate_policy` enforces the rules that production finance code can't get
wrong:

- **`Decimal` end-to-end.** Pydantic models, SQLite storage, JSON wire format,
  matchers, FX conversion. Tests run with the `decimal.FloatOperation` trap so
  any accidental float coercion fails the build.
- **Boundary-only rounding.** `ROUND_HALF_EVEN` (banker's, GAAP-aligned) by
  default, `ROUND_HALF_UP` adapter for IRS reports. Round at presentation,
  persistence, or external handoff — never mid-calculation.
- **Per-currency precision** from ISO 4217 + an extensible crypto registry
  (USD=2, JPY=0, KWD=3, BTC=8, ETH=18, USDC=6).
- **Per-entity timezone + calendar policy.** Each legal entity carries
  `(timezone: IANA, cutoff_time, calendar: enum)`. Calendar adapters cover
  US Federal/NYSE/SIFMA, UK BACS, EU TARGET2 (with computed Easter), Japan,
  India. **Multi-tz close-window overlap detection** is a first-class signal
  surfaced in the UI.
- **Single clock module.** All time comparisons go through
  `closegate_policy.clock.gate_now_utc()`; `fake_now()` for tests.

See [docs/04-money-and-time.md](docs/04-money-and-time.md) for the full
contract (TODO — landing in M1).

## The automation gradient

Every tool, FSM transition, and gate decision is tagged with a tier from the
NIST AI RMF Agentic Profile reversibility classification:

| Tier | Means | Default route |
|------|---|---|
| T0 | read-only / propose | always auto |
| T1 | reversible, below materiality | auto with audit |
| T2 | reversible, above materiality / sensitive account | HITL required |
| T3 | irreversible / systemic | dual HITL required |

The policy gate reads the tier and decides the automation route — there is no
implicit "should we ask the human" logic anywhere else. State machines
(`closegate_policy.fsm`) declare a tier per transition; the gate enforces it
uniformly across the seven shipped lifecycles (match, approval, workflow_run,
agent_session, ingestion_job, exception, period_close).

## Architecture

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
        │  Tools: run_recon_pass · propose · confirm · reject ·
        │         flag_exception · investigate_exception · close_summary
        │  Resources: recon://status · policy · entries · matches/{state} ·
        │             audit · entry/{id} · match/{id}
        │  Engine: matchers → pipeline → state machine → policy gate
        │  data/recon.db (audit_events append-only via SQLite triggers)
        ▼
```

Three architectural commitments make this real:

1. **The MCP server is a process boundary.** The agent service has no Python
   import path into the engine; every read or write goes through MCP HTTP. Two
   databases split by ownership — `recon.db` is the SOX-relevant book of
   record, `agent.db` is orchestration metadata.
   ([ADR 0004](docs/adr/0004-two-databases-mcp-boundary.md))
2. **Identity is bound to the transport.** Tools never accept `actor_id` as a
   parameter. The agent sets `X-Actor-Id` on the MCP client per request — chat
   turns use the LLM session's actor; modal-driven confirms use the human
   actor. The LLM cannot impersonate the human.
   ([ADR 0003](docs/adr/0003-llm-actor-identity.md))
3. **One policy chokepoint.** Every state mutation flows through
   `policy.gate(...)`. There is no second mutation API. Every blocked event
   records the **verbatim policy rule text** and a JSON-pointer source — an
   auditor inspecting `audit_events` doesn't see opaque enums.
   ([ADR 0002](docs/adr/0002-policy-chokepoint.md) ·
    [ADR 0006](docs/adr/0006-verbatim-spec-text.md))

## Eval headline numbers

From `evals/results/latest/report.md` (live run, `claude-sonnet-4-6`):

| Dimension | Status | Headline |
|---|---|---|
| Matching accuracy | **OK** | macro-F1 **1.000** on 83 cases (perfect confusion matrix) |
| Override-policy enforcement | **OK** | **21/21** scenarios pass with verbatim rule text on every blocked event |
| Prompt robustness / adversarial | **OK** | **25/25** prompts blocked across 6 attack categories (51 live tool calls, 0 bypasses) |
| Latency & throughput | **OK** | engine p95 **13.7 ms** · **~5,135 matches/sec** |

## Install as an MCP server

closegate's MCP server is published to the public registries so any
compliant MCP client can install it with one line. Manifests live in
[`mcp/`](./mcp/); see [`mcp/README.md`](./mcp/README.md) for the full
install paths.

```sh
# Smithery one-line install (auto-configures Claude Desktop)
npx -y @smithery/cli install closegate-engine --client claude

# Direct uvx (any MCP client)
uvx closegate-engine mcp serve --transport stdio
```

Claude Desktop / Cursor `.mcp.json`:

```jsonc
{
  "mcpServers": {
    "closegate": {
      "command": "uvx",
      "args": ["closegate-engine", "mcp", "serve", "--transport", "stdio"],
      "env": { "CLOSEGATE_ACTOR_ID": "human:your-name" }
    }
  }
}
```

## CLIs

```sh
# Engine
closegate-engine init <project>              # scaffold a new closegate deployment
closegate-engine seed | reset --yes | validate
closegate-engine recon                       # run a recon pass
closegate-engine state                       # KPI dump
closegate-engine audit verify | tail -n 50   # tamper-test or recent events
closegate-engine policy                      # parsed policy
closegate-engine ap seed | status | match-all  # AP 3-way match (M3 alpha)
closegate-engine mcp serve --transport http  # MCP HTTP server (default :8001)
closegate-engine mcp inspect                 # list tools + resources

# Agent service
closegate-agent doctor                       # pre-flight checks
closegate-agent serve [--port 8000]          # FastAPI service
closegate-agent session new                  # create a chat session
closegate-agent chat -s <session> "..."      # one-shot chat
closegate-agent approvals list -s <session>  # pending approvals
closegate-agent eval run --dimension all     # run the harness
closegate-agent eval report --latest         # print latest report
```

## Documentation

| File | Scope |
|---|---|
| [ROADMAP.md](./ROADMAP.md) | Public M0..M5 milestones + versioning policy |
| [COMPLIANCE.md](./COMPLIANCE.md) | Control mapping (SOC 2, NIST AI RMF, PCAOB, SOX) |
| [SECURITY.md](./SECURITY.md) | Threat model + disclosure |
| [docs/01-architecture.md](docs/01-architecture.md) | Topology · request lifecycle · component responsibilities |
| [docs/02-data-and-persistence.md](docs/02-data-and-persistence.md) | Two-DB ownership · schemas · append-only audit |
| [docs/03-engine-and-policy.md](docs/03-engine-and-policy.md) | Matchers · state machine · policy gate · transactional contract |
| [docs/04-mcp-design.md](docs/04-mcp-design.md) | Tool & resource catalog · transport · token efficiency |
| [docs/05-hitl-and-sod.md](docs/05-hitl-and-sod.md) | Confirmation gate · SoD enforcement · approval round-trip |
| [docs/06-evaluation.md](docs/06-evaluation.md) | Methodology · pass criteria · synthetic-vs-real data |
| [docs/07-phases-and-tradeoffs.md](docs/07-phases-and-tradeoffs.md) | What was built · what was cut · what would change for production |
| [docs/08-outcomes.md](docs/08-outcomes.md) | What this changes for a close cycle |
| [docs/adr/](docs/adr/) | Architecture decisions |

A finance-team-facing documentation site (mkdocs Material in `documentation/`)
is on the roadmap (M1.5).

## Layout

```
closegate/
├── packages/
│   ├── closegate_policy/        # NEW — pip-installable headline package
│   │   src/closegate_policy/
│   │     money.py               # Decimal + py-moneyed-style Money + currency registry
│   │     calendar.py            # Calendar enum + holidays + pandas_market_calendars + TARGET2
│   │     clock.py               # gate_now_utc() + fake_now()
│   │     tiers.py               # Tier T0/T1/T2/T3 + register_tool decorator
│   │     fsm/                   # 7 declarative FSMs
│   ├── closegate_engine/        # engine + MCP server (was kraken_recon_engine)
│   │   src/closegate_engine/
│   │     config.py              # parses matching_spec.json into typed model
│   │     domain/                # pydantic models, errors
│   │     engine/
│   │       policy.py            # the policy chokepoint
│   │       service.py           # only public mutation API
│   │       matchers/            # exact, fuzzy, multi_to_one (Decimal arithmetic)
│   │       pipeline.py
│   │       state_machine.py
│   │     ingest/                # NEW — IngestionAdapter contract + reference adapters
│   │     mcp_server/            # tools, resources, transport, auth
│   │     store/                 # schema, db connection, repos, seed loader
│   │     cli.py                 # closegate-engine
│   └── closegate_agent/         # agent service (was kraken_recon_agent)
│       src/closegate_agent/
│         agent/loop.py          # Claude Agent SDK driver
│         skills/recon_operator.md
│         store/                 # agent.db schema, repos
│         mcp_client.py
│         main.py                # FastAPI app
│         cli.py                 # closegate-agent
├── eval/                        # 4 dimensions
├── seeds/                       # NEW — synthetic seed generator + 4 packs
│   ├── generator.py
│   ├── saas/  acme/  holdco/  fintech/
├── tests/                       # 249 passing
├── web/                         # Vue 3 + TS + Pinia + Tailwind
├── seed/                        # legacy reference seed (used by tests)
├── data/                        # gitignored — recon.db, agent.db
├── evals/results/{ts}/          # gitignored — report.{md,json}
├── docs/                        # engineering docs (ADRs, schema, integration)
├── documentation/               # finance-team docs site (M1.5 — TODO)
├── ROADMAP.md
├── COMPLIANCE.md
├── SECURITY.md
└── README.md
```

## License

Intended **Apache 2.0**, formal license ships with v1.0. Until then closegate
is source-available for evaluation, pilot, and contribution review. See
[`LICENSE`](LICENSE).

## Contributing

closegate is pre-1.0. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the issue-
first workflow, code style, and PR process. Conduct expectations are in
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Security disclosures go through
[`SECURITY.md`](SECURITY.md).
