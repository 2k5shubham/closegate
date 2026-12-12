# Roadmap

closegate is pre-1.0. This file is the public version of the milestones from
the design plan; it is updated after each milestone ships.

## Versioning policy (pre-1.0)

We follow the FastAPI / Pydantic pattern for pre-1.0 frameworks:

- **`0.x.y`** — `x` minor releases may contain breaking changes; `y` patch
  releases are additive only.
- **Pin tight** in your dependencies until 1.0 — `closegate-policy==0.X.Y`,
  not `closegate-policy>=0.X`.
- Breaking changes will always include a deprecation warning in the prior
  release plus a migration note in the changelog. Breakage without warning is
  treated as a bug.

A formal deprecation policy + LTS branch promise lands at v1.0.

## Status legend

| Status | Meaning |
|---|---|
| **Done** | Shipped in `main` and tested |
| **In progress** | Code exists; tests partial or under refactor |
| **Designed** | Plan committed, code not started |
| **Possible** | Mentioned but not yet committed |

---

## M0 — Foundation refactor (was: kraken-branded vertical slice → closegate)

| Sub | Item | Status |
|---|---|---|
| M0.1 | Pre-flight preservation of seed/specs/eval baselines + pytest baseline (105 passing) | **Done** |
| M0.2 | Money + time correctness layer: Decimal end-to-end, ISO 4217 + crypto registry, ROUND_HALF_EVEN default + ROUND_HALF_UP IRS adapter, calendar enum + `holidays` + `pandas_market_calendars` + TARGET2 adapters, single clock module, `FloatOperation` test trap | **Done** |
| M0.3 | Synthetic seed generator (deterministic faker+numpy) with 4 packs (saas, acme, holdco, fintech); ingestion adapter contract + 3 reference adapters (json_seed, csv, bring_your_own); per-entity timezone+calendar policy with multi-tz close-overlap detection | **Done** |
| M0.4 | Tier model (T0/T1/T2/T3) + register_tool decorator; 7 declarative FSMs (match, approval, workflow_run, agent_session, ingestion_job, exception, period_close); StateMachine/Transition/Invariant primitives; atomic txn context, advisory locks, outbox worker, aged-exception sweeper, schema additions | **Done** — gate-extraction integration and recovery sweeper rolled into M2 |
| M0.5 | Strip kraken; rename packages, env vars, modules across ~210 occurrences | **Done** |
| M0.6 | Purge `/specs/` interview-takehome PDF + .gitignore protections | **Done** |
| M0.7 | Skill rewrite: remove kraken-specific framing | **Done** |
| M0.8 | Eval fixture regeneration with statistical parity to baseline | **Done** — `eval/baseline_manifest.json` + `eval/regenerate.py` + `bench --regenerate` drift detector |
| M0.9 | Clean-slate git re-init (single fresh "Initial commit"); new GitHub repo | **Done** — fresh `Initial commit — closegate v0.1.0` (44bc735) on `main`, force-pushed to `esploro-group/closegate` after explicit user confirmation |

## M1 — Headline package + engineering docs

| Sub | Item | Status |
|---|---|---|
| M1.1 | README rewrite (hero, four pillars, quickstart, eval leaderboard) | **Done** |
| M1.2 | `docs/` rewrite (architecture, ADRs, money+time guide) | **Done** — 9 numbered architecture docs, 8 ADRs, 2 RFCs |
| M1.3 | `COMPLIANCE.md` (control mapping with citations) | **Done** |
| M1.4 | `SECURITY.md` (threat model + disclosure policy + go-live checklist) | **Done** |
| M1.5 | `ROADMAP.md` (this file) | **Done** |
| M1.6 | Hosted demo files (Dockerfile + fly.toml + canned-response mode) | **Done** — `deploy/Dockerfile` + `deploy/fly.toml` shipped; still requires user-controlled hosting account to deploy |
| M1.7 | PyPI publish workflow for `closegate-policy`, `closegate-engine`, `closegate-agent`, `closegate` | **Done** — `.github/workflows/pypi-publish.yml` shipped; still requires PyPI credentials to fire |

## M1.5 — Documentation site for finance teams

A separate mkdocs Material site under `documentation/` targeted at controllers,
CFOs, and external auditors. **Not** the engineering docs in `docs/` — written
for a non-technical reader who needs to evaluate, pilot, or adopt closegate.

| Sub | Item | Status |
|---|---|---|
| M1.5.1 | mkdocs Material infrastructure + GH Actions Pages deploy + custom domain `docs.esploro.group/closegate/` | **Done** — `mkdocs.yml` + `.github/workflows/documentation-deploy.yml` shipped |
| M1.5.2..10 | ~36 Tier 1 markdown pages: for-finance-teams, for-cfos (incl. ROI calculator), for-auditors, concepts, workflows/reconciliation, adoption (30-60-90 pilot plan), policy-library, tutorials, for-engineers (developer hooks), integrations, reference, about | **Done** — 112 markdown pages across all sections; de/fr/ja locale scaffolds present under `site/` |

## M2 — UX upgrade for HITL

Approval inbox, side-by-side diff drawer, reasoning + glass-box audit replay,
batch ops, KPI dashboard with multi-tz overlap warnings, manager escalation,
mobile-responsive approval queue.

Status: **In progress**. Architecture from M0.4 (FSMs + audit) is the substrate.

| Sub | Item | Status |
|---|---|---|
| M2.1 | Approval inbox + escalation queue (`EscalationInbox.vue`, `ApprovalModal.vue`, `ExceptionQueue.vue`) | **Done** |
| M2.2 | Side-by-side diff drawer (`EntryDiff.vue`, `ApThreeWayDiff.vue`) | **Done** |
| M2.3 | Glass-box audit replay (`AuditTrailViewer.vue`, `EvalResultsViewer.vue`) | **Done** |
| M2.4 | Batch ops (`BatchActionBar.vue`, `BatchResultModal.vue` + AP variants) | **Done** |
| M2.5 | KPI dashboard with multi-tz overlap warnings (`KpiStrip.vue`, `KpiSparkline.vue`, `MultiTzOverlapBanner.vue`) | **Done** |
| M2.6 | Manager escalation (`EscalateButton.vue`, `EscalationInbox.vue`) | **Done** |
| M2.7 | Mobile-responsive verification pass (Tailwind defaults present; needs phone QA) | **In progress** |
| M2.8 | Recovery sweeper for orphan workflow runs (`workers/recovery_sweeper.py`; releases stale advisory locks) | **Done** |

## M3 — Second reference workflow: AP 3-way match

PO ↔ invoice ↔ goods-receipt match. Cleanest possible SoD demo (requestor ≠
approver ≠ payer). Adversarial cases: duplicate invoice, vendor-bank-change
attempt, invoice-without-PO above threshold.

Plus the production-vendor ingestion adapters that AP needs: Stripe, Plaid,
Mercury, QuickBooks, NetSuite, Codat, Merge.

Status: **In progress**.

| Sub | Item | Status |
|---|---|---|
| M3.1 | Core AP 3-way matcher (`workflows/ap_three_way/` — matchers, models, repos, MCP tools/resources, seed loader) | **Done** |
| M3.2 | AP web UI (`ApInvoiceQueue.vue`, `ApSummaryStrip.vue`, `ApEntityBreakdown.vue`, `ApThreeWayDiff.vue`, `ApBatchActionBar.vue`, `ApBatchResultModal.vue`) | **Done** |
| M3.3 | Vendor adapters: Stripe, Plaid, Mercury, QuickBooks, NetSuite | **Done** |
| M3.4 | Vendor adapters: Codat, Merge | **Done** — `ingest/vendors/codat.py` + `merge.py`, Protocol-conformant scaffolds |
| M3.5 | AP-side KPI/dashboard parity with reconciliation | **Done** — `workflows/ap_three_way/kpi.py` + `ap://kpi-history` MCP resource + `ApKpiStrip.vue` (invoice_count, pending_approvals, exceptions, aging buckets, DPO, exposure) |

## M4 — Distribution channels

Slack + Teams approval bots (deeplink-back to canonical web record); MCP
registry submission; `uvx closegate init` bootstrap with workflow templates;
3-min Loom demo; Show HN; LangGraph + Mastra template gallery submissions.

Status: **In progress**.

| Sub | Item | Status |
|---|---|---|
| M4.1 | Slack approval bot (Block Kit, deeplink-back) | **Done** |
| M4.2 | Teams approval bot (Adaptive Card 1.5, deeplink-back) | **Done** |
| M4.3 | MCP registry manifests (`mcp/server.json` + `mcp/smithery.yaml`) | **Done** — submission pends PyPI publish + GHCR image |
| M4.4 | `uvx closegate init` bootstrap (`@app.command("init")` + `init_template/`) | **Done** |
| M4.5 | 3-min Loom demo | **Designed** |
| M4.6 | Show HN launch | **Designed** |
| M4.7 | LangGraph + Mastra template gallery submissions | **In progress** — `templates/langgraph-recon/` + `templates/mastra-recon/` scaffolded; gallery PRs pending (see `docs/template-submission-checklist.md`) |

## M5 — Compliance & community

### Phase 5a — compliance & community

| Item | Status |
|---|---|
| SOC 2 readiness mapping in `COMPLIANCE.md` (Type 1 → Type 2 sequence) | **Possible** |
| RFC repo bootstrap (Astro stage-3 RFC template; first RFC = `policy.yaml` schema) | **Possible** |
| Deprecation policy published before 1.0; LTS branch promised at 1.0 | **Done** — `docs/DEPRECATION.md` (two-minor-release window; LTS promise scheduled for 1.0) |
| `closegate-cli migrate` codemod for policy.yaml schema migrations | **Done** — `closegate_policy.migrations` registry + `closegate-engine policy-migrate` CLI (1.0 → 1.1 migration shipped) |
| GitHub Discussions enabled, monthly office hours, contributor onboarding | **Possible** |

### Phase 5b — international expansion (post-US-traction)

The architecture is jurisdiction-extensible from day one (per-entity calendar,
currency-aware Money, calendar adapters). M5b adds the **content + locale +
policy library** layer.

| Item | Status |
|---|---|
| Documentation i18n (en-GB, de-DE, fr-FR, ja-JP) | **Possible** |
| Jurisdiction policy libraries: UK (HMRC, FRS 102/IFRS, BACS), EU (VAT OSS, IFRS, TARGET2, GDPR Article 22), APAC (J-GAAP, IFRS for India/Singapore, JPY/INR precision, BoJ/RBI calendars) | **Possible** |
| Currency display localization tests across all locales | **Possible** |
| Calendar adapters: BACS (UK), TSE (JP), NSE/BSE (India) | **Done** — adapters shipped under `closegate_policy.calendar`; tests pin headline holiday closures in `tests/test_calendar_{bacs,tse,nse}.py` |
| Localized "controller day in the life" narratives | **Possible** |
| Multi-jurisdiction reference workflow ("global SaaS with US parent + UK and DE subs") | **Possible** |

## M6 — Drop-in deployment + enterprise SSO

Make closegate trivially deployable behind any modern IdP so finance teams
can pilot it without writing infrastructure code. Hybrid SSO approach:
native OIDC inside the agent service for modern providers; SAML 2.0 via
reverse-proxy for legacy enterprise / regulated environments.

| Sub | Item | Status |
|---|---|---|
| M6.1 | Dev-mode banner driven by `/healthz` `environment` field + Vite DEV (amber bar; hidden in prod) | **Done** — `web/src/components/DevBanner.vue` + `AgentSettings.environment` |
| M6.2 | Auto-load demo data on container start (idempotent; `CLOSEGATE_SEED_PACK=saas\|acme\|holdco\|fintech\|none`) | **Done** — `deploy/entrypoint.sh` + `closegate-engine seed --pack` |
| M6.3 | `docker-compose.yml` at repo root: three services (engine + agent + web), shared image switched by `SERVICE` env var, healthchecks + depends_on | **Done** |
| M6.4 | Native OIDC backend (`OIDCBackend.resolve()` via authlib; `/auth/login`, `/auth/callback`, `/auth/logout`, `/auth/me`; signed-cookie sessions via itsdangerous) | **Done** — covered by 29 new tests in `tests/test_oidc_backend.py` + `tests/test_auth_middleware.py` |
| M6.5 | FastAPI auth middleware: per-request actor resolution; dev/header-trust fallback for `make demo` + tests; 401 → redirect to `/auth/login` for browser requests | **Done** |
| M6.6 | Web 401 handler + user widget (`useCurrentUser` composable, header dropdown with sign-out) | **Done** |
| M6.7 | Per-IdP wiring guides: Entra ID, Okta, Google Workspace, Cloudflare Access, SAML via oauth2-proxy | **Done** — 5 pages under `documentation/integrations/sso-*.md` |
| M6.8 | `docker-compose.proxy.yml` overlay for oauth2-proxy + SAML translator pattern | **Done** |

---

## M7 — Outstanding tail: SOC 2 Type 2, jurisdictions, extensibility, ROI

The "honest outstanding tail" — close the gap between markdown promises and
shipped code. SOC 2 readiness becomes operational (Type 2 monitoring),
jurisdiction prose becomes executable YAML + new APAC packs, the
multi-jurisdiction workflow becomes fully runnable, FX + IC matching ship
as extensible Protocol+registry adapters, and case studies cite live
`impact-calc` numbers via a workspace ROI widget.

### Workstream A — code-doable cleanup

| Sub | Item | Status |
|---|---|---|
| A.1 | Flip M0.9 (git history re-init) to Done | **Done** |
| A.2 | `CLOSEGATE_HEADER_TRUST_HEADER` + `_PREFIX` env override on `HeaderTrustBackend` (Cloudflare Access / oauth2-proxy formats) + 14 tests | **Done** — `tests/test_header_trust_backend.py` |
| A.3 | Recovery sweeper startup integration (`deploy/entrypoint.sh` + Makefile + `closegate-engine sweep-stale-locks` alias) | **Done** |
| A.4 | Outbox dead-letter worker — `DEAD_LETTER` state + `OUTBOX_DEAD_LETTER` audit event + `closegate-engine outbox status\|drain` CLIs | **Done** |
| A.5 | Mobile-responsive sweep — workspace + AP pages | **Done** |
| A.6 | `make case-study` + `make demo-holdco` Makefile targets | **Done** — impl in F.5 / E.2 |
| A.7 | Per-entity policy override enforcement — `entities[*].overrides.materiality_threshold_usd` routed through the gate's materiality + rationale checks; 7 new tests | **Done** — `packages/closegate_policy/tests/test_gate_per_entity.py` |

### Workstream B — SOC 2 complete

| Sub | Item | Status |
|---|---|---|
| B.1 | Tighten COMPLIANCE.md citations to `file.py:line` precision | **Done** |
| B.2 | `closegate-engine audit-evidence-export` CLI — 7-file PBC bundle (audit sample, actors, dead letters, policy versions, eval runs, sweeper runs, README) | **Done** — `packages/closegate_engine/.../soc2.py` + 5 tests |
| B.3 | `closegate-engine soc2-monitor` CLI + `.github/workflows/soc2-monitor-nightly.yml` + `docs/SOC2_OPERATING_PROCEDURES.md` | **Done** — 3 more tests |
| B.4 | Self-attested readiness report template | **Done** — `documentation/about/soc2-self-attestation.md` |
| B.5 | Type 2 evidence package doc | **Done** — `documentation/for-auditors/type-2-evidence-package.md` |

### Workstream C — jurisdiction policy libraries

| Sub | Item | Status |
|---|---|---|
| C.1 | 11 executable `starter-policies/yaml/*.yaml` files (US + UK + EU + JP + IN + AU + CA + holdco + SOX + fintech + saas) | **Done** |
| C.2 | `Calendar.AU_ASX` + `Calendar.CA_TSX` + `CIVIL_AU` + `CIVIL_CA` + tests | **Done** |
| C.3 | `seeds/jp-multi/` (JP-parent + IN-sub) + `seeds/apac-holdco/` (5-entity APAC) | **Done** |
| C.4 | Prose starter docs refreshed with "Run this policy" callouts | **Done** |

### Workstream D — extensible adapters: FX + IC matcher

| Sub | Item | Status |
|---|---|---|
| D.1 | `FxRateAdapter` Protocol + registry | **Done** — `packages/closegate_policy/src/closegate_policy/fx.py` |
| D.2 | `FixedRateAdapter` + `EcbDailyRatesAdapter` + `OpenExchangeRatesAdapter` (scaffold) | **Done** — 23 tests in `tests/test_fx_adapter.py` |
| D.3 | `IntercompanyMatcher` Protocol + registry | **Done** |
| D.4 | `NoOpMatcher` + `AccountCodePairMatcher` (1500-X ↔ 2500-X) + `JsonRulesMatcher` | **Done** — 17 tests in `tests/test_intercompany_matcher.py` |
| D.5 | `MatchType.INTERCOMPANY` + pipeline integration | **Done** |
| D.6 | Adapter + integration tests | **Done** |
| D.7 | `documentation/concepts/fx-rates.md` + `concepts/intercompany-matching.md` + reference pages | **Done** |

### Workstream E — multi-jurisdiction reference workflow

| Sub | Item | Status |
|---|---|---|
| E.1 | `closegate-engine demo multi-jurisdiction` CLI | **Done** |
| E.2 | `make demo-holdco` wraps + opens workspace at 5-entity pack | **Done** |
| E.3 | End-to-end test (`tests/test_multi_jurisdiction_workflow.py`) — 7 integration tests | **Done** |
| E.4 | Walkthrough doc + multi-tz concept doc refreshed | **Done** |

### Workstream F — case studies + ROI widget

| Sub | Item | Status |
|---|---|---|
| F.1 | `closegate-engine impact-calc` CLI + `packages/closegate_engine/.../impact.py` | **Done** |
| F.2 | 3 polished case studies (saas / fintech / apac-holdco) opening with "Reproduce these numbers" sections | **Done** |
| F.3 | `RoiWidget.vue` in Advanced tab + `/impact-calc` agent endpoint + types + api client | **Done** |
| F.4 | `documentation/for-cfos/roi-calculator.md` refreshed with live-widget callout | **Done** |
| F.5 | `make case-study` target wired to `impact-calc --out` | **Done** |

### M7 acceptance

- `make test` exits 0 — **986 passed, 2 skipped** (was 876+; +110 new across workstreams)
- `make demo` works unchanged
- `mkdocs build` succeeds (286 pages)
- `closegate-engine impact-calc --seed-pack apac-holdco` produces deterministic ROI in <5s
- `closegate-engine audit-evidence-export --since 2025-01-01 --until 2027-01-01 --out evidence.zip` produces a 7-file bundle
- `closegate-engine soc2-monitor` runs deterministic eval dimensions + writes a monitoring artifact
- 11 starter YAML policies validate via `closegate-engine policy validate`
- `CLOSEGATE_FX_ADAPTER=ecb_daily` switches FX source at runtime; `CLOSEGATE_IC_MATCHER=account_code_pair` surfaces IC pairs as a first reconciliation pass

---

## How decisions get made

For now (pre-1.0), the maintainer makes the call. After v1.0, decisions of
moderate scope or above will go through a lightweight RFC process modeled on
Astro's stage-3 template. Until then, an issue + reasoned proposal is the
fastest path to influence.

## How to suggest a change

File an issue with:
1. The use case (who you are, what you're trying to do)
2. The smallest concrete change you'd like to see
3. What you've already tried or considered

We do not currently accept large drive-by PRs without prior issue discussion —
the design surface is still settling. Small fixes (docs, typos, lint) are
always welcome.
