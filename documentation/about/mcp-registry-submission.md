---
title: closegate MCP registry submission — modelcontextprotocol + Smithery
description: Step-by-step walkthrough for submitting closegate's MCP server to the official registry and Smithery, with prereqs, PR body, and post-merge follow-up.
---

# MCP registry submission

<div class="answer-box" markdown>
**This page walks an adopter (or the maintainer) through submitting
closegate's MCP server to the public registries.** Once listed, any
compliant MCP client — Claude Desktop, Cursor, OpenAI Apps SDK, Mastra
— can install it with one line. The manifests already exist; what
remains is the registry PRs (`modelcontextprotocol/registry`) and the
Smithery listing, both gated on a clean PyPI publish and the
drift-guard test.
</div>

The manifests already exist at
[`mcp/server.json`](https://github.com/esploro-group/closegate/blob/main/mcp/server.json)
and
[`mcp/smithery.yaml`](https://github.com/esploro-group/closegate/blob/main/mcp/smithery.yaml).
What's left is the submission itself, which requires repo-write
access on the target registries — that's why the maintainer (not a
GitHub Action) drives this.

## Prereqs

Before opening any submission PR:

- [ ] PyPI publish succeeded for the version listed in
  `mcp/server.json` (run `make publish-pypi` for the checklist).
- [ ] Docker image pushed to GHCR for the same version.
- [ ] `uv run pytest -q` shows the full tool count matches
  `mcp/server.json` (drift-guard in
  `tests/test_mcp_registry_manifest.py`).
- [ ] `mkdocs build --strict` passes.
- [ ] One end-to-end smoke from a fresh venv:
  ```sh
  uvx closegate-engine init test-deployment --workflow=both
  cd test-deployment
  uvx --from closegate-engine closegate-engine validate
  ```

## 1. Submit to `registry.modelcontextprotocol.io`

The official MCP registry accepts `server.json` files via PRs to
<https://github.com/modelcontextprotocol/registry>.

```sh
# From a fresh clone of modelcontextprotocol/registry
git checkout -b add-closegate-engine
mkdir -p data/servers/io.github.closegate
cp /path/to/closegate/mcp/server.json data/servers/io.github.closegate/closegate-engine.json
git add data/servers/io.github.closegate/closegate-engine.json
git commit -m "Add closegate-engine MCP server"
git push -u origin add-closegate-engine
gh pr create \
  --title "Add closegate-engine MCP server" \
  --body "$(cat <<'EOF'
**Server**: closegate-engine — the policy chokepoint for finance AI
agents. Open-source reference architecture (Apache-2.0) for finance
teams putting AI agents in front of reconciliation + AP 3-way match
workflows without losing audit-grade controls.

**Highlights**:
- 16 MCP tools (recon + AP), each tier-annotated (T0/T1/T2/T3 per
  NIST AI RMF Agentic Profile)
- Verbatim policy-clause refusal on every blocked decision
- Append-only audit log with tamper-evident SQLite triggers
- Stripe / Plaid / Mercury / QuickBooks / NetSuite ingestion
  scaffolds; CSV + bring-your-own escape hatches
- Slack / Teams notifier scaffolds; outbox-pattern delivery
- Vue workspace + AP queue UI (separate package)

**Verification**:
- `uvx closegate-engine init test --workflow=both`
- `uv run pytest -q` in the closegate repo (659+ tests passing)
- Tool list pinned via `tests/test_mcp_registry_manifest.py`
- `mkdocs build --strict` clean
EOF
)"
```

After submission:

- The registry team typically responds within a week.
- Address review feedback in-place (registry's CI re-runs on push).
- Once merged, the entry appears at
  <https://registry.modelcontextprotocol.io/servers/io.github.closegate/closegate-engine>
  within minutes.

## 2. Submit to Smithery

Smithery accepts listings via the web UI at <https://smithery.ai/new>
(no PR workflow needed for first listing).

1. Sign in with GitHub.
2. Click *Add Server*.
3. Point at `https://github.com/esploro-group/closegate` and select
   `mcp/smithery.yaml` as the manifest path.
4. Smithery's CI runs the listing's `configSchema` against a fresh
   sandbox to confirm install works. This typically takes ~2 min.
5. Once green, the listing is live at
   <https://smithery.ai/server/closegate-engine>.

## 3. Update closegate's own docs

After both submissions succeed:

- [ ] Update `README.md` to point Smithery install commands at the
  live listing.
- [ ] Update [`mcp/README.md`](https://github.com/esploro-group/closegate/blob/main/mcp/README.md)
  to remove "(scheduled)" language.
- [ ] Add the registry badges to README hero:
  ```markdown
  [![MCP Registry](https://img.shields.io/badge/MCP-registry-blue)](https://registry.modelcontextprotocol.io/servers/io.github.closegate/closegate-engine)
  [![Smithery](https://img.shields.io/badge/Smithery-listed-green)](https://smithery.ai/server/closegate-engine)
  ```

## 4. Announce

See [launch announcement](launch-announcement.md) for templates of:

- Show HN post
- LinkedIn announcement
- Finance-Twitter thread
- LangGraph + Mastra template-gallery submissions

## What if the submission is rejected

The registry teams typically reject for one of three reasons:

1. **Tool description quality** — vague or marketing-language
   descriptions get bounced. Our descriptions are technical and
   tier-annotated, so this should be fine.
2. **Install verification failed** — usually a PyPI publish gap.
   Confirm `pip install closegate-engine` works in a fresh venv
   before re-submitting.
3. **Naming collision** — unlikely for `io.github.closegate` but
   if so, the registry team will suggest a namespace.

If rejected, fix the cause and re-open the PR; don't open a new
one (preserves the conversation).

## Why the maintainer does this manually

Auto-publishing to public registries from CI is high-blast-radius
work — a bad manifest landing in the registry is visible to every
MCP client immediately. The Makefile (`make publish-pypi` /
`make deploy-demo`) is similarly user-gated for the same reason.
Both submission steps take ~10 minutes of maintainer attention and
unlock weeks of adopter time.

## See also

- [`mcp/server.json`](https://github.com/esploro-group/closegate/blob/main/mcp/server.json)
  — the canonical registry manifest
- [`mcp/smithery.yaml`](https://github.com/esploro-group/closegate/blob/main/mcp/smithery.yaml)
  — the Smithery listing
- [`mcp/README.md`](https://github.com/esploro-group/closegate/blob/main/mcp/README.md)
  — adopter-facing install paths
- [Launch announcement](launch-announcement.md) — post-submission
  community outreach templates
- [Roadmap](roadmap.md) — M4.5 lives here
