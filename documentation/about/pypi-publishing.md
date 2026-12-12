---
title: closegate PyPI + GHCR publishing playbook — release sequence, squat protection, SEO
description: Step-by-step release playbook for cutting a closegate version to PyPI and GHCR — trusted publisher setup, squat-protection bookings, README SEO, post-publish discovery surfaces.
---

# PyPI + GHCR publishing playbook

<div class="answer-box" markdown>
**This page is the release playbook for cutting a closegate version to PyPI and GHCR.** It assumes you've read [ROADMAP M1.7 (PyPI publish workflow)](roadmap.md) and have maintainer-level access to the `esploro-group/closegate` repo. The flow is gated by manual approval at two points (PyPI environment, GHCR environment) so an accidental tag push can't auto-publish.
</div>

## Package + image inventory

| Artifact | Registry | Path |
|---|---|---|
| `closegate-policy` | PyPI | <https://pypi.org/project/closegate-policy/> |
| `closegate-engine` | PyPI | <https://pypi.org/project/closegate-engine/> |
| `closegate-agent` | PyPI | <https://pypi.org/project/closegate-agent/> |
| `closegate` (umbrella) | PyPI | <https://pypi.org/project/closegate/> |
| `closegate-engine` | GHCR | `ghcr.io/neul-labs/closegate-engine` |
| `closegate-agent` | GHCR | `ghcr.io/neul-labs/closegate-agent` |
| `closegate-web` | GHCR | `ghcr.io/neul-labs/closegate-web` |
| `closegate-demo` | GHCR | `ghcr.io/neul-labs/closegate-demo` |

PyPI name availability was verified on 2026-06-01 — all four canonical names AVAILABLE. Same date verified `close-gate`, `closegate-mcp`, `closegate-ai`, `closegate-cli`, `closegate-sdk`, `closegateai`, `mcp-closegate` all AVAILABLE.

## One-time setup (run before the first tag push)

### 1. Reserve the four canonical PyPI names

Sign in at <https://pypi.org/manage/account/publishing/> and configure a **Trusted Publisher** for each of the four projects:

- **Publisher:** GitHub
- **Owner:** `neul-labs`
- **Repository:** `closegate`
- **Workflow:** `pypi-publish.yml`
- **Environment:** `pypi`

For each project, click "Add a new pending publisher" with those values. The first tag push will create the project, after which the binding persists.

### 2. Book squat-protection placeholders

PyPI name-similarity rules (PEP 541) make adjacent-name squatting easy. Book these as 0.0.1 placeholder packages with a single `README.md` line that redirects to the canonical name:

```text
closegate-mcp      → closegate-engine (this is the MCP server)
closegate-ai       → closegate (this is the umbrella)
closegate-cli      → closegate-engine + closegate-agent ship their own CLIs
closegate-sdk      → closegate-policy (this is the Python SDK)
closegateai        → closegate (typo variant)
mcp-closegate      → closegate-engine (word-order variant)
close-gate         → closegate (hyphen variant)
```

Each placeholder takes 5 minutes — same Trusted Publisher binding to the same `esploro-group/closegate` repo + workflow + `pypi` environment. The cost is trivial; the benefit is owning the neighbourhood so a competitor or attacker can't publish a malicious `closegate-mcp` that gets installed via typo.

For each placeholder, ship a one-paragraph README pointing users to the canonical project:

```markdown
# closegate-mcp (placeholder — see closegate-engine)

This package name is reserved by the closegate project to prevent
typosquatting. The actual MCP server lives at:

  pip install closegate-engine

See https://pypi.org/project/closegate-engine/ for the canonical install.
```

### 3. Create the `pypi` GitHub Environment

Settings → Environments → New environment → name: `pypi`. Add a "Required reviewers" protection rule with the maintainer's GitHub handle. The Trusted Publisher binding is environment-scoped — without this, the OIDC token PyPI receives doesn't carry the environment claim and the publish is rejected.

Optionally create a `testpypi` environment too (lighter or no protection rule) so `workflow_dispatch -f target=testpypi` dry-runs are quick.

### 4. (Optional) Wire Docker Hub mirror

Apply to the [Docker-Sponsored Open Source program](https://docs.docker.com/trusted-content/dsos-program/) for pull-rate-limit relief on the four mirrored images. Then:

- Settings → Secrets and variables → Actions → **Secrets** → add `DOCKERHUB_TOKEN`
- Settings → Secrets and variables → Actions → **Variables** → add `DOCKERHUB_USERNAME`

`docker-publish.yml` skips Docker Hub if `DOCKERHUB_USERNAME` is unset, so this step is genuinely optional.

## Release sequence

### Dry-run (no upload, any branch)

```sh
make publish-pypi-dryrun                              # local build + twine check
gh workflow run pypi-publish.yml --ref <branch> -f target=testpypi
gh workflow run docker-publish.yml --ref <branch> -f tag=dryrun -f push=false
```

### Production tag

```sh
scripts/bump-version.sh 0.1.1                         # bump all 4 pyprojects atomically
$EDITOR CHANGELOG.md                                  # add [0.1.1] section
make test                                             # 986 passing, 2 skipped
make publish-pypi-dryrun                              # final local validation
make docs-build                                       # mkdocs strict
git commit -am "Release v0.1.1"
git tag -a v0.1.1 -m "Release 0.1.1"
git push origin main && git push origin v0.1.1        # fires both publish workflows
```

Both `.github/workflows/pypi-publish.yml` and `.github/workflows/docker-publish.yml` fire on `v*` tag push. They run in parallel; expect ~6 minutes wall-clock to complete.

## Post-publish discovery sequence

Once the tag fires PyPI + GHCR, submit the following in order. Each step compounds — later steps reference earlier ones, so don't reorder.

1. **MCP registry** — submit `mcp/server.json` PR to <https://github.com/modelcontextprotocol/registry>. Walkthrough: [MCP registry submission](mcp-registry-submission.md).
2. **Smithery** — submit `mcp/smithery.yaml` at <https://smithery.ai/new>.
3. **Docker MCP Catalog** — new in 2025; Docker Inc curates MCP-server images. Submit at <https://hub.docker.com/u/mcp>.
4. **awesome-mcp-servers** — submit PR to <https://github.com/punkpeye/awesome-mcp-servers>. Wait for MCP registry listing first — the registry URL is the credibility marker.
5. **FINOS Project Hub** — community listing per [FINOS positioning](finos.md). Lightweight; no governance change.
6. **LangGraph template gallery** — PR to <https://github.com/langchain-ai/langgraph> with the `templates/langgraph-recon/` scaffold.
7. **Mastra template gallery** — PR with the `templates/mastra-recon/` scaffold.

## SEO + AI-search posture

The four PyPI READMEs and the top-level `README.md` are written to rank for the following canonical phrases:

- **"open-source policy gate for finance AI agents"** (primary, brand-defining)
- **"open-source MCP server for finance / reconciliation / AP 3-way match"** (closegate-engine)
- **"open-source alternative to BlackLine / FloQast / Numeric / Vic.ai / Ramp / Brex"** (top-level)
- **"FastAPI Claude Agent SDK OIDC SSO"** (closegate-agent)
- **"Python Decimal money Calendar TARGET2 BACS NSE"** (closegate-policy)

Each PyPI page carries a comparison table vs commercial vendors and a 6–8-question FAQ section — both formats are aggressively extracted by Perplexity, Google AI Overviews, and ChatGPT browsing.

The mkdocs site separately ships `llms.txt` + `llms-full.txt` via `mkdocs-llmstxt`, plus per-page meta descriptions via `mkdocs-meta-descriptions-plugin`, plus an RSS feed via `mkdocs-rss-plugin` for the freshness signal that Perplexity and Google AI Overviews weight heavily.

## Rollback

PyPI does not allow re-uploading a version. If `v0.1.1` is broken:

1. **Don't yank yet** — yanking leaves the broken release installable explicitly (`pip install closegate-policy==0.1.1`); make sure that's what you want.
2. Cut `v0.1.2` with the fix via the standard release sequence.
3. Once `v0.1.2` is live and verified, optionally yank `v0.1.1` via `pip` UI on each affected project.

GHCR + Docker Hub images can be tag-overwritten in emergencies (`docker push ... :0.1.1` again from a fixed commit), but **don't** — bump to `:0.1.2` instead. Mutable image tags are an anti-pattern; the supply-chain audit signal is broken otherwise.

## Links

- [`.github/workflows/pypi-publish.yml`](https://github.com/esploro-group/closegate/blob/main/.github/workflows/pypi-publish.yml) — PyPI workflow source
- [`.github/workflows/docker-publish.yml`](https://github.com/esploro-group/closegate/blob/main/.github/workflows/docker-publish.yml) — GHCR + Docker Hub workflow source
- [`scripts/bump-version.sh`](https://github.com/esploro-group/closegate/blob/main/scripts/bump-version.sh) — atomic version bump across 4 pyprojects
- [`mcp/README.md`](https://github.com/esploro-group/closegate/blob/main/mcp/README.md) — MCP install paths
- [ROADMAP M1.7](https://github.com/esploro-group/closegate/blob/main/ROADMAP.md) — original PyPI workflow design
