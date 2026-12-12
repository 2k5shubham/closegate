# Template gallery submission checklist

We ship two starter templates under [`templates/`](../templates) — one
LangGraph (Python), one Mastra (TypeScript) — both driving the same
reconciliation close via the closegate MCP server. This page is the
checklist for getting them accepted into the respective galleries.

## Common prereqs (apply before either submission)

- [ ] `closegate-engine` published to PyPI at the version pinned in
      both templates (`pyproject.toml` / `package.json`).
- [ ] `uvx closegate-engine` resolves and runs against a clean machine
      (no editable install).
- [ ] Both templates run green against the SaaS seed pack on a fresh
      checkout: `uv run main.py` / `npm run demo` exit 0.
- [ ] README in each template links back to <https://docs.esploro.group/closegate/>
      and the LICENSE matches the gallery's accepted licenses
      (Apache-2.0 is fine for both).
- [ ] `.env.example` files do NOT contain real keys (`grep -i
      sk_live_\|sk-ant-[A-Z0-9_]` is empty).

## LangGraph community examples

Target repo: <https://github.com/langchain-ai/langgraph/tree/main/examples>

- [ ] Fork the `langgraph` repo.
- [ ] Copy `templates/langgraph-recon/` to
      `examples/closegate-reconciliation/` in the fork.
- [ ] Confirm the example is referenced from
      `examples/README.md` under an appropriate category (likely
      "Tools & Integrations").
- [ ] Ensure the example is self-contained — no implicit dependencies
      on the parent `langgraph` repo's tooling beyond what
      `pyproject.toml` pins.
- [ ] Open a PR referencing the closegate docs site + this template
      directory.

## Mastra templates

Target repo: <https://github.com/mastra-ai/mastra/tree/main/templates>

- [ ] Fork the `mastra` repo.
- [ ] Copy `templates/mastra-recon/` to `templates/closegate-recon/`
      in the fork.
- [ ] Add an entry to `templates/README.md` with a one-line
      description and a link to closegate's docs site.
- [ ] Run `npm run typecheck` in the template directory; PR must pass
      Mastra's CI which type-checks all templates.
- [ ] Open a PR referencing the closegate docs site + this template
      directory.

## After acceptance

- [ ] Update `README.md` and `documentation/about/launch-announcement.md`
      with the live gallery links.
- [ ] Cross-link from the templates' own READMEs to the merged PRs so
      external contributors can see the canonical version.
- [ ] Re-run both templates against the merged version to confirm no
      gallery-side rewrites broke the demo.

## When to skip

If either gallery's contribution policy changes (e.g. they require a
deeper rewrite to fit their canonical template structure), prefer
publishing the template as a **standalone repo** in the closegate
GitHub org and submitting that link to the gallery rather than
forcing a rewrite that drifts from the in-repo source of truth.
