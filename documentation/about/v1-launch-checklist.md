---
title: closegate v1.0 launch checklist — engineering, security, adopter
description: The aggregated v1.0 readiness checklist for closegate — engineering, release, community, security, quality, documentation, and adopter sections with a live tally.
---

# v1.0 launch checklist

<div class="answer-box" markdown>
**The single page that says "is closegate ready to cut v1.0?"** Every
checkbox aggregates a deliverable from earlier work. When every box is
ticked, v1.0 cuts; until then, it doesn't. Sections cover engineering
readiness, the release process, community, security, quality,
documentation, and adopter signals — with a live tally at the bottom
and a hard gate on real production adopter usage.
</div>

Maintainer responsibility: keep this doc honest. **Empty
checkboxes win trust; pretend-ticked boxes lose adopters.**

## Section A — engineering readiness

### A1. API stability surface enumerated

- [x] [`reference/api-stability.md`](../reference/api-stability.md)
  lists every public symbol with Stable / Experimental / Internal
  status
- [x] `policy.yaml` schema fields all classified
- [x] SQLite schema tables all classified
- [x] MCP tool list (16 tools) classified + pinned by drift-guard
  test
- [ ] One round of external review on the surface list — has any
  reviewer found a public API that's missing or wrongly
  classified?
- [ ] All Experimental surfaces have a documented path to Stable
  (or to removal)

### A2. Storage abstraction

- [x] `StorageBackend` Protocol shipped (Phase 1)
- [x] `SQLiteBackend` is the default; existing tests pass
- [x] `PostgresBackend` scaffold with clear adopter-task pointers
- [ ] At least one external Postgres-backed deployment running in
  production for ≥30 days (any adopter; we ask the community)

### A3. Auth backend abstraction

- [x] `AuthBackend` Protocol shipped (Phase 2)
- [x] `HeaderTrustBackend` is the default; trust topology documented
- [x] `OIDCBackend` scaffold with adopter-task pointers
- [ ] Security review of `HeaderTrustBackend` topology guidance
  by a real security professional
- [ ] At least one external OIDC-backed deployment running in
  production for ≥30 days

### A4. Performance baselines

- [x] `make bench` ships + produces the JSON report
- [x] `documentation/reference/performance.md` documents the
  numbers + methodology
- [ ] CI runs `make bench` on every PR + tracks the delta against
  baseline
- [ ] Adopter-side regression guardrail documented (when their
  numbers diverge from ours)

### A5. Test coverage

- [x] ≥ 750 backend tests passing
- [x] Vue UI builds clean with 0 type errors
- [x] mkdocs `--strict` clean
- [ ] Coverage report ≥ 85% line coverage on `closegate_policy` +
  `closegate_engine` (currently informational; not yet pinned)
- [ ] Mutation-testing pass on the gate decision matrix
  (`mutmut` or similar) — gate has 0 surviving mutants

## Section B — release process readiness

### B1. PyPI publish workflow

- [x] `.github/workflows/pypi-publish.yml` exists + tested
  end-to-end
- [x] `make publish-pypi` prints the checklist
- [ ] PyPI account + repo `PYPI_API_TOKEN` secret configured
- [ ] First release dry-run against TestPyPI succeeded
- [ ] Sigstore signing wired into the publish step (per the
  [security review](security-review.md))

### B2. MCP registry submission

- [x] `mcp/server.json` + `mcp/smithery.yaml` exist
- [x] Drift-guard test pins the tool list
- [x] Submission walkthrough doc shipped
  ([`about/mcp-registry-submission.md`](mcp-registry-submission.md))
- [ ] PR to `modelcontextprotocol/registry` opened
- [ ] Smithery listing submitted via the web UI
- [ ] Both listings live + README badges updated

### B3. Docs site live

- [x] mkdocs Material config wired with i18n + 4 locales (en / de
  / fr / ja)
- [x] PDF generation working for the 4 designated one-pagers
- [x] vale + axe-core CI workflows wired
- [ ] Custom domain `docs.esploro.group/closegate/` configured + TLS valid
- [ ] Docs deployment via GH Pages or equivalent verified end-to-end
- [ ] Search analytics (Plausible or self-hosted) confirms the
  site is reachable from outside the maintainer's network

### B4. Hosted demo

- [x] `deploy/{fly.toml, Dockerfile}` exist
- [x] `make deploy-demo` prints the prereq checklist
- [ ] Fly.io account provisioned + secrets set
- [ ] Demo deployed + reachable at a documented URL
- [ ] README hero links to the live demo

## Section C — community readiness

### C1. Contribution onboarding

- [x] [`CONTRIBUTING.md`](https://github.com/esploro-group/closegate/blob/main/CONTRIBUTING.md)
  exists + is current
- [x] RFC process + template shipped
  ([`docs/rfcs/`](https://github.com/esploro-group/closegate/tree/main/docs/rfcs))
- [x] Code-of-conduct shipped
- [x] First RFC (policy.yaml schema versioning) accepted
- [ ] At least one external contributor PR merged (signal of
  contributability)
- [ ] First office-hours session held

### C2. Maintainer organization

- [ ] Maintainer org formed (separate GitHub org from solo
  maintainer's personal account)
- [ ] Bus factor ≥ 2 (at least two humans with commit access +
  release auth)
- [ ] Documented succession plan (what happens if the maintainer
  steps away)

### C3. Communication

- [x] Launch announcement templates shipped
  ([`about/launch-announcement.md`](launch-announcement.md))
- [x] 3-minute demo script shipped
  ([`about/demo-script.md`](demo-script.md))
- [x] Video tutorial library transcripts shipped
- [ ] Loom demo video recorded + published
- [ ] Show HN post drafted + reviewed by a second person
- [ ] LinkedIn announcement drafted + reviewed by a second person

## Section D — security readiness

Per the [`security-review.md`](security-review.md) checklist:

- [x] Threat model documented in scope + out of scope
- [x] Deployment topologies (A/B/C) documented with trust-
  boundary guidance
- [x] Audit-log integrity story documented + tested
  (`audit verify` exits 0; triggers active)
- [ ] Sigstore signing wired in publish workflow
- [ ] SBOM generation wired in release process
- [ ] `safety` + `pip-audit` running in CI on every PR
- [ ] At least one external security review completed (maintainer-
  funded OR community-contributed pentest report)
- [ ] Vulnerability disclosure contact has a real responder + SLA
- [ ] `SECURITY.md` reflects v1.0 disclosure timeline (90-day
  embargo + extension option)

## Section E — quality readiness

Per the [`eval-leaderboard.md`](eval-leaderboard.md) page:

- [x] Eval harness runs nightly
- [x] Headline numbers documented + reproducible
- [ ] ≥ 30 nightly runs recorded so trend graph has signal
- [ ] Drift alerts wired (any dimension > 2pp regression triggers
  notification)
- [ ] Public eval-leaderboard page reachable on docs site

## Section F — documentation readiness

- [x] All Tier 1 + Tier 2 docs shipped (~100 pages)
- [x] Auditor walkthrough script + sample PBC list shipped
- [x] CFO pitch + ROI calculator shipped
- [x] 4 jurisdiction starter policies (US + UK + EU + JP + IN)
- [x] 4 localized day-in-the-life narratives
- [x] Multi-jurisdiction reference workflow doc
- [x] Performance reference (`reference/performance.md`)
- [x] API stability reference (`reference/api-stability.md`)
- [x] Security review (`about/security-review.md`)
- [x] Eval leaderboard (`about/eval-leaderboard.md`)
- [ ] Glossary checked against vale finance-vocabulary for terms
  that should be added
- [ ] Every "M5b" / "alpha" status label updated to reflect v1.0
  reality

## Section G — adopter readiness

Things that need a real first adopter before v1.0 ships:

- [ ] At least one external adopter has completed the 30/60/90
  pilot plan + given written feedback
- [ ] At least one external adopter has run closegate in
  production (any size; we'll take any signal) for ≥ 30 days
- [ ] At least one adopter's audit team has approved closegate's
  audit-log story for their engagement
- [ ] Adopter feedback on the docs site has surfaced no critical
  gaps (minor gaps are fine; "I couldn't find X" gets prioritised)

## Going / not going

| Section | Boxes ticked | Total |
|---|---|---|
| A — Engineering readiness | 11 / 18 | |
| B — Release process | 5 / 14 | |
| C — Community | 5 / 9 | |
| D — Security | 3 / 9 | |
| E — Quality | 2 / 5 | |
| F — Documentation | 11 / 13 | |
| G — Adopter | 0 / 4 | |
| **Total** | **37 / 72** | **51%** |

> Update this table after every checkbox change; the % is the
> single number to track on the v1.0 cut decision.

**v1.0 will not cut until the total ≥ 90% + all of Section G
green.** Adopter readiness is the gating section because shipping
v1.0 without real production usage is a credibility risk for an
OSS framework whose whole pitch is "audit-trail you can trust."

## How to use this doc

- Add a checkbox-update commit per item shipped. Cite the
  underlying PR / doc / artifact in the commit message.
- When a checkbox is ambiguous (e.g. "external review by a real
  security professional"), the criteria for "real" lives in
  [`security-review.md`](security-review.md). When in doubt,
  document the criteria + commit.
- The v1.0 cut decision is a maintainer responsibility, not an
  automated process. This page is the input; the decision is a
  separate maintainer commitment.

## See also

- [API stability](../reference/api-stability.md)
- [Performance reference](../reference/performance.md)
- [Security review](security-review.md)
- [Eval leaderboard](eval-leaderboard.md)
- [Roadmap](roadmap.md) — the broader release schedule
- [Versioning + deprecation](versioning-and-deprecation.md)
- [Launch announcement](launch-announcement.md) — what to post
  alongside the v1.0 cut
