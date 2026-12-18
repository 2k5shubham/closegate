# Roadmap

closegate is pre-1.0. This file explains where the project is going and in what order. The live
version is the set of [GitHub milestones](https://github.com/esploro-group/closegate/milestones) and
the [roadmap board](https://github.com/orgs/esploro-group/projects/1); every item below is an issue
there, and this file is updated when the milestones change.

Items labelled [`roadmap`](https://github.com/esploro-group/closegate/issues?q=is%3Aopen+label%3Aroadmap)
are larger pieces of work that one person can own end to end. Each one names the modules it touches,
says when it is done, and lists the design questions to settle before coding. Comment on an issue to
claim it; [CONTRIBUTING.md](CONTRIBUTING.md) has the details.

## Versioning policy (pre-1.0)

We follow the FastAPI / Pydantic pattern for pre-1.0 frameworks:

- **`0.x.y`**: `x` minor releases may contain breaking changes; `y` patch releases are additive only.
- **Pin tight** in your dependencies until 1.0: `closegate-policy==0.X.Y`, not `closegate-policy>=0.X`.
- Breaking changes will always include a deprecation warning in the prior release plus a migration
  note in the changelog. Breakage without warning is treated as a bug.

A formal deprecation policy is in [docs/DEPRECATION.md](docs/DEPRECATION.md); an LTS branch promise
lands at 1.0.

## 0.2: controls that match the docs

[Milestone](https://github.com/esploro-group/closegate/milestone/1)

Make every control closegate describes true in the code, and make it installable.

| Area | Issues |
|---|---|
| The gate applies materiality and the never-auto-confirm strategies to LLM actors | [#2](https://github.com/esploro-group/closegate/issues/2) (done) |
| The engine loads the `policy.yaml` it tells users to edit | [#20](https://github.com/esploro-group/closegate/issues/20) (done) |
| First-run commands fail cleanly | [#22](https://github.com/esploro-group/closegate/issues/22), [#24](https://github.com/esploro-group/closegate/issues/24) |
| 0.1.1 on PyPI from esploro-group; container images; MCP registry listing | [#3](https://github.com/esploro-group/closegate/issues/3), [#4](https://github.com/esploro-group/closegate/issues/4), [#6](https://github.com/esploro-group/closegate/issues/6) |
| MCP Python SDK 2.x; deployed docs site; integration smoke tests in CI | [#5](https://github.com/esploro-group/closegate/issues/5), [#7](https://github.com/esploro-group/closegate/issues/7), [#12](https://github.com/esploro-group/closegate/issues/12) |
| Domain review of the materiality, segregation-of-duties and sign-off defaults | [#13](https://github.com/esploro-group/closegate/issues/13) |

How materiality and human sign-off should apply to LLM actors is being settled in the
[RFC](https://github.com/esploro-group/closegate/discussions/17).

## 0.3: one gate for every action

[Milestone](https://github.com/esploro-group/closegate/milestone/2)

Make the policy gate the single place every control lives, and make policies testable, traceable
and observable.

| Item | Size |
|---|---|
| [#30](https://github.com/esploro-group/closegate/issues/30) One gate for every action: AP and payment-run controls move into `evaluate()` with a general action model | L |
| [#31](https://github.com/esploro-group/closegate/issues/31) Decision records and policy what-if: gate inputs and a policy fingerprint on every decision; replay history under a candidate policy | L |
| [#21](https://github.com/esploro-group/closegate/issues/21) The model, a system-prompt hash and the session id on LLM-actor audit rows | M |
| [#32](https://github.com/esploro-group/closegate/issues/32) Policy tests: `closegate-engine policy test` with decision tables, run for every starter policy in CI | M |
| [#33](https://github.com/esploro-group/closegate/issues/33) OpenTelemetry traces and metrics for MCP tool calls and gate decisions | M |
| [#34](https://github.com/esploro-group/closegate/issues/34) Ingestion adapters wired into the engine, and one real connector (QuickBooks Online) end to end | L |

## Later: beyond reconciliation and AP

[Milestone](https://github.com/esploro-group/closegate/milestone/3)

| Item | Size |
|---|---|
| [#36](https://github.com/esploro-group/closegate/issues/36) Journal entry review workflow with period close | L |
| [#35](https://github.com/esploro-group/closegate/issues/35) Postgres storage backend, with the audit log kept append-only | L |
| [#37](https://github.com/esploro-group/closegate/issues/37) A policy proxy that puts the gate in front of third-party MCP servers | L |

The open research questions feed into this milestone and may add items to it: segregation of duties
across agent chains ([#14](https://github.com/esploro-group/closegate/issues/14)), whether a rationale
can stand in for a human sign-off ([#15](https://github.com/esploro-group/closegate/issues/15)) and
tamper-evident audit logs ([#16](https://github.com/esploro-group/closegate/issues/16)). They are
collected in [Discussions](https://github.com/esploro-group/closegate/discussions/18).

## What is already in the repository

The reconciliation workflow runs end to end; the AP three-way match is alpha. Also in place: the
pure-function gate in `closegate-policy`, `Decimal` money with ISO 4217 precision, per-entity time
zones and business-day calendars, declarative state machines, the MCP server with tiered tools, the
web workspace, Slack and Teams notifications through an outbox, OIDC and header-trust
authentication, the SOC 2 evidence export, FX and intercompany-matching adapters, and the agent
framework examples listed in the README.

Some pieces are scaffolds rather than working features, and the items above say so where it matters:
the seven vendor ingestion adapters (Stripe, Plaid, Mercury, QuickBooks Online, NetSuite, Codat,
Merge) raise `NotImplementedError` in `fetch_entries`
([#34](https://github.com/esploro-group/closegate/issues/34)), the Postgres backend is a scaffold
([#35](https://github.com/esploro-group/closegate/issues/35)), the period-close state machine is not
used by the engine ([#36](https://github.com/esploro-group/closegate/issues/36)), and the engine does
not read `policy.yaml` yet ([#20](https://github.com/esploro-group/closegate/issues/20)).

An earlier version of this file tracked the initial build as milestones M0 to M7. That history is in
Git and in [CHANGELOG.md](CHANGELOG.md).

## How decisions get made

Before 1.0 the maintainer makes the final call. Design questions are discussed in the open first: as
an [Ideas discussion](https://github.com/esploro-group/closegate/discussions/categories/ideas) shaped
like the [LLM-actor RFC](https://github.com/esploro-group/closegate/discussions/17) (background,
question, options with trade-offs, a leaning), and, for changes to the `policy.yaml` schema or tier
semantics, through the formal process in [docs/rfcs/](docs/rfcs/README.md).

## How to suggest a change

File an issue with:

1. The use case (who you are, what you are trying to do)
2. The smallest concrete change you would like to see
3. What you have already tried or considered

Please discuss large changes in an issue or in Discussions before opening a pull request; the design
surface is still settling. Small fixes (docs, typos, lint) are always welcome.
