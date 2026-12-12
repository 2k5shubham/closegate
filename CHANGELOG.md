# Changelog

All notable changes to closegate are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); closegate follows the FastAPI / Pydantic pre-1.0 versioning policy (see [ROADMAP.md](ROADMAP.md#versioning-policy-pre-10)) — `0.x.y` minor bumps may contain breaking changes; patch releases are additive only. Pin tight in your dependencies (`closegate-policy==0.X.Y`) until 1.0.

## [Unreleased]

## [0.1.0] — first public release

The four PyPI packages (`closegate-policy`, `closegate-engine`, `closegate-agent`, `closegate`) and the four GHCR / Docker Hub images (`closegate-engine`, `closegate-agent`, `closegate-web`, `closegate-demo`) cut their first public release.

### Added

- **`closegate-policy`** — the standalone policy chokepoint:
  - Decimal-end-to-end `Money` + ISO 4217 + crypto registry (ROUND_HALF_EVEN default, ROUND_HALF_UP IRS adapter)
  - Per-entity business-day `Calendar` enum with adapters over `holidays` and `pandas_market_calendars` — US_FEDERAL, US_NYSE, US_SIFMA, EU_TARGET2, UK_BACS, JP_BOJ, AU_ASX, CA_TSX, NSE/BSE, civil-day calendars
  - Tier model (T0/T1/T2/T3) + `register_tool` decorator
  - 7 declarative FSMs (match, approval, workflow_run, agent_session, ingestion_job, exception, period_close)
  - `FxRateAdapter` Protocol + registry — three adapters ship (fixed, ECB daily, OpenExchangeRates scaffold) — register your own via `register_fx_adapter`
  - `IntercompanyMatcher` Protocol + registry — `NoOpMatcher`, `AccountCodePairMatcher`, `JsonRulesMatcher`
  - Atomic txn context, advisory locks, outbox worker, aged-exception sweeper

- **`closegate-engine`** — the MCP server + reference workflows:
  - Reconciliation pipeline (exact → multi-to-one → fuzzy)
  - AP 3-way matcher (PO ↔ invoice ↔ goods-receipt) with full SoD chain (requestor → coder → approver → payer)
  - 19 MCP tools tier-routed by reversibility (`mcp/server.json`)
  - Append-only SQLite audit store with `BEFORE UPDATE` / `BEFORE DELETE` triggers
  - 7 vendor ingestion adapters (Stripe, Plaid, Mercury, QuickBooks, NetSuite, Codat, Merge)
  - 11 starter `policy.yaml` libraries (US + UK + EU + JP + IN + AU + CA + holdco + SOX + fintech + saas)
  - `closegate-engine init` — `uvx` bootstrap with `policy/` + seed templates
  - SOC 2 Type 2 monitoring: nightly evidence sweep + `audit-evidence-export` PBC bundle
  - Slack + Teams approval notifiers with deeplink-back

- **`closegate-agent`** — the FastAPI agent loop + HITL approval API:
  - Claude Agent SDK integration with pinned-model support
  - HITL approval inbox + escalation queue
  - Two SSO backends: header-trust (reverse proxy) + native OIDC (authlib)
  - Per-IdP wiring guides for Entra ID, Okta, Google Workspace, Cloudflare Access, SAML via oauth2-proxy

- **`closegate`** — umbrella metapackage that pins the three siblings together

- **Distribution**
  - PyPI publish workflow (`pypi-publish.yml`) — Trusted Publisher (OIDC), `pypi` GitHub Environment with manual-approval rule
  - GHCR + Docker Hub multi-arch image publishing (`docker-publish.yml`) — `linux/amd64` + `linux/arm64`
  - MCP registry manifest (`mcp/server.json`) + Smithery listing (`mcp/smithery.yaml`)
  - LangGraph + Mastra template gallery scaffolds (`templates/langgraph-recon/`, `templates/mastra-recon/`)

### Testing

- 986 passing tests across the workspace
- 4-dimension eval harness (matching accuracy, policy enforcement, adversarial robustness, latency)

[Unreleased]: https://github.com/esploro-group/closegate/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/esploro-group/closegate/releases/tag/v0.1.0
