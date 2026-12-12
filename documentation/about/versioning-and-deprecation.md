---
title: closegate versioning and deprecation policy — pre-1.0 + v1.0 LTS
description: How closegate handles breaking changes, deprecations, and the path to v1.0 — public API surface, deprecation timeline, codemod policy, and pinning guidance.
---

# Versioning + deprecation policy

<div class="answer-box" markdown>
**How closegate handles breaking changes, deprecations, and the path
to v1.0.** This page is the contract adopters can build pinning and
upgrade strategies against. Pre-1.0 (`0.x.y`) follows the FastAPI /
Pydantic convention: minor releases may break, patch releases never.
At v1.0 closegate commits to strict semver, an 18-month LTS branch, a
6-month deprecation window, and codemods for every non-trivial
migration.
</div>

## Pre-1.0 — where we are

closegate is **`0.x.y`**. Per [semver.org](https://semver.org/) and
the FastAPI/Pydantic/Astro convention for pre-1.0 frameworks:

- **`x` (minor)** releases MAY contain breaking changes. Always read
  the release notes before bumping.
- **`y` (patch)** releases are additive only — bug fixes, doc
  improvements, internal refactors that don't touch the public API.

**Recommended pinning:** `closegate-policy==0.X.Y` (exact pin) or
`~=0.X.Y` (compatible-release within the X.Y line). Avoid `>=0.X` —
the next minor may break you.

## What "public API" means

The closegate public API surface is:

| Component | What's stable | What can change |
|---|---|---|
| `closegate_policy.*` symbols in `__all__` | The signature + behavior | Internal implementation |
| `closegate_engine.workflows.*` model + matcher contracts | The MatchOutcome enum, ThreeWayMatch shape | Wire-format internal additions |
| MCP tool names + tier assignments | The tier of each registered tool | Internal call paths |
| `policy.yaml` schema | Field names, value types, required-ness | New optional fields |
| SQLite schema | Existing tables/columns/types | Additive new tables/columns |
| Audit event schema | The set of `event_type` values + `payload_json` keys | New optional fields |
| Verbatim policy rule text behavior | Audit rows always carry `rule_text` + `rule_source` | Source-pointer format details |

Anything not in this list is implementation detail. We may rename
internal modules, refactor private helpers, or restructure tests
without notice.

## Deprecation process

When a public API needs to break:

1. **Deprecation in release X.N**:
   - Add a `DeprecationWarning` raised at first use
   - Update the docstring + the changelog entry to name the removal version
   - Add a migration note to `MIGRATION.md` (the doc lands at v0.5)
   - Ship the replacement API alongside the deprecated one

2. **Removal in release X.N+2 (minimum)**:
   - Two minor releases between deprecation and removal
   - The removal is a breaking change → announced in the X.N+2 minor's
     release notes prominently

3. **Codemod assistance**:
   - For non-trivial migrations, ship a `closegate-cli migrate <pattern>`
     codemod (M5 roadmap)

Pre-1.0 we may compress this timeline if the deprecated API is unsafe
(security issue, gate-bypass risk). Such cases are announced via the
disclosure channel in [SECURITY.md](https://github.com/esploro-group/closegate/blob/main/SECURITY.md).

## What 1.0 promises

Released v1.0 (target: post-M5 maturity) commits to:

- **Strict semver**: minor releases never break public API
- **LTS branch**: each major version has an 18-month security-only
  support window after the next major releases
- **6-month deprecation window minimum** for any public-API removal
- **Codemods for every non-trivial migration**
- **Annual roadmap RFC** under the Astro stage-3 RFC process

We will not promise these pre-1.0 because we're still finding the right
shape; pinning saves you regardless.

## What's *not* covered by versioning

- **`policy.yaml` content** — the file is yours; closegate ships
  starter policies but doesn't ship-and-bump your file. You manage its
  versioning per your team's PR-review process.
- **Audit log retention** — closegate imposes none. Your backup
  pipeline owns this.
- **LLM provider model versions** — Anthropic publishes their own
  versioning; pin `CLOSEGATE_AGENT_MODEL` explicitly.
- **External adapters** (Stripe, NetSuite, etc.) — these will pin
  vendor API versions in their own modules; treat closegate's adapter
  modules like vendor-API client libraries.

## Upgrade testing

Before every minor-version bump:

```sh
# 1. Pin the new version
uv add 'closegate-policy~=0.X+1.0'

# 2. Run the eval harness against your data
make eval

# 3. Compare against the previous run
diff evals/results/<previous>/report.json evals/results/latest/report.json

# 4. Spot-check the audit log for new event_types or payload keys
sqlite3 data/recon.db "SELECT DISTINCT event_type FROM audit_events"
```

Treat any eval regression or new-event-type as a pre-deploy investigation,
not a post-deploy surprise.

## How to know what's in a release

| Channel | What |
|---|---|
| `CHANGELOG.md` | Per-release: features, bugfixes, breaking changes, deprecations |
| `MIGRATION.md` (v0.5+) | Recipes for non-trivial migrations |
| GitHub Releases | Auto-generated from CHANGELOG; subscribe to the repo's release notifications |
| `closegate-policy --version` | The installed version |

## Pre-1.0 release cadence

We aim for monthly minor releases (`0.X.0` → `0.X+1.0`) and patch
releases as needed. Releases are tagged `v0.X.Y` in git; see
[ROADMAP.md](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md)
for the milestone-to-version mapping.

| Release | Target | Headlines |
|---|---|---|
| **v0.1** | shipped (alpha) | M0 + M1 + M1.5 + M3 alpha |
| **v0.2** | TBD | M3.1 (FastMCP wiring) + M3.3 (payment_run FSM) ✓ already in tree |
| **v0.3** | TBD | M3.4 (real-vendor adapters) — Stripe + Plaid + Mercury |
| **v0.4** | TBD | M3.4 cont. (QuickBooks + NetSuite) + M2 UX (approval inbox redesign) |
| **v0.5** | TBD | M4 (Slack/Teams bots, MCP registry, uvx init) + MIGRATION.md |
| **v0.9** | TBD | feature complete; release-candidate phase |
| **v1.0** | TBD | LTS commitment; SOC 2 readiness mapping certified |

The mapping above is aspirational — we don't ship dates pre-1.0,
we ship readiness. Track [ROADMAP.md](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md)
for the actual sequence.

## Where to go next

- [SOC 2 readiness mapping](soc2-readiness.md) — the compliance side
- [Roadmap](roadmap.md) — what's shipping next
- [Why open source](why-open-source.md) — why we ship under this model
- [ROADMAP.md (repo)](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md) — the engineering milestone breakdown
