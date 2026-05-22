# Asset placeholders — inventory + replacement spec

This file is the **single source of truth** for every placeholder asset the
docs site and root README reference. Each entry lists:

- Target file path (the placeholder lives there now; replace in place)
- Spec — what the final asset should depict, dimensions, format
- Where it's referenced (so you can sanity-check after replacement)

Replace placeholders as design work lands; keep the file paths stable so
nothing else has to change.

## Logos

| File | Spec | Referenced from |
|---|---|---|
| `logo.svg` | Wordmark "closegate" + mark. 240×80, SVG. Light background. Used in README hero + large surfaces. | `README.md` |
| `logo-light.svg` | Same as `logo.svg` but optimized for light backgrounds (white text → dark text). | mkdocs theme variants (future) |
| `logo-dark.svg` | Same as `logo.svg` but optimized for dark backgrounds. | mkdocs theme variants (future) |
| `logo-mark.svg` | Square mark only (no wordmark). 64×64, SVG. Used in browser tab, MCP registry, Smithery, OG card overlay. | `mkdocs.yml` `theme.logo` |
| `favicon.svg` | 32×32-rendered version of `logo-mark.svg`. SVG (modern browsers) + PNG fallback if needed. | `mkdocs.yml` `theme.favicon` |

**Current state:** All five exist as monochrome SVG placeholders. The mark
is a simplified portal-with-checkmark in blue-grey + amber. Replace with
the polished brand identity once design lands.

## Hero images

| File | Spec | Referenced from |
|---|---|---|
| `hero-policy-gate.svg` | 720×360 hero diagram. Depicts GL + subledger + bank feed flowing into a tier-gated policy gate; gate branches to audit log + HITL approval; right side shows downstream (NetSuite / Slack / Teams). Color palette: blue-grey gate, amber audit, rose HITL, emerald downstream. | `README.md`, `documentation/index.md` |
| `hero-finance.svg` (TODO) | Persona-specific hero for `for-finance-teams/`. Controller at a desk; close calendar; approval queue UI mockup. | `documentation/for-finance-teams/` (future) |
| `hero-ai-architect.svg` (TODO) | Persona-specific hero for `for-ai-architects/`. Code editor + agent graph + MCP arrow. | `documentation/for-ai-architects/` (future) |
| `hero-cto.svg` (TODO) | Persona-specific hero for `for-engineers/`. Architecture-block-diagram aesthetic. | `documentation/for-engineers/` (future) |
| `hero-auditor.svg` (TODO) | Persona-specific hero for `for-auditors/`. Walkthrough script + control matrix. | `documentation/for-auditors/` (future) |

**Current state:** `hero-policy-gate.svg` is an inline SVG placeholder with
the correct layout but minimal styling. Replace with a Figma export.

## OpenGraph cards

| File | Spec | Referenced from |
|---|---|---|
| `og-card-default.png` (TODO) | 1200×630 OG card. Logo + tagline + brand background. Used as fallback when the mkdocs `social` plugin can't generate a per-page card. | `documentation/overrides/partials/meta.html` (future explicit reference) |

**Current state:** Not yet shipped. The mkdocs Material `social` plugin
auto-generates per-page OG cards at build time (in CI when Cairo is
installed). The fallback OG card is a polish item for the launch.

## Demo videos

All video placeholders are currently **HTML comments** in markdown — no
broken `<video>` tags. The comment block in each location lists the
target path + spec.

| Target file | Spec | Referenced from (comment) |
|---|---|---|
| `demos/recon-close.mp4` | 30–90s Loom: engine ingests GL + SL → recon pass proposes matches → above-threshold matches route to HITL → audit log entries replay in workspace. | `README.md`, `documentation/index.md` |
| `demos/recon-close-thumbnail.png` | 720×405 still frame from the above video (the workspace KPI strip at peak). | Same as above (poster image). |
| `demos/approval-inbox.mp4` (TODO) | ~30s Loom: human approver lands in workspace from a Slack deeplink, reviews the diff, approves. | `documentation/concepts/hitl-approvals.md` (future) |
| `demos/ap-three-way.mp4` (TODO) | ~60s Loom: AP 3-way match walkthrough — invoice + PO + GR side-by-side, variance highlighted, T2 approval. | `documentation/workflows/ap-3-way-match/` (future) |
| `demos/multi-tz-overlap.mp4` (TODO) | ~30s Loom: holdco workspace showing the multi-tz overlap banner; controller toggles entities. | `documentation/concepts/multi-tz-close-overlap.md` (future) |

**Embed pattern (use once recorded):**

```markdown
<p align="center">
  <a href="https://www.loom.com/share/REPLACE-ID">
    <img src="assets/demos/recon-close-thumbnail.png" alt="60-second demo" width="720" />
  </a>
</p>
```

Or, for self-hosted MP4:

```markdown
<video controls width="720" poster="assets/demos/recon-close-thumbnail.png">
  <source src="assets/demos/recon-close.mp4" type="video/mp4">
</video>
```

## Adopter logos

| File pattern | Spec | Referenced from |
|---|---|---|
| `adopters/{name}.svg` (TODO) | Single-color SVG of each pilot/adopter who's consented to be listed. 120×40 standard. | `documentation/index.md` "Built for" section |

**Current state:** Not yet shipped. The "Built for" section on the
homepage stays in narrative form until at least 3 adopter logos exist
with written consent.

## Concept diagrams

| Target file | Concept | Spec |
|---|---|---|
| `diagrams/policy-gate-flow.svg` (TODO) | `concepts/the-policy-gate.md` | Detailed flowchart of one gate decision |
| `diagrams/approval-envelope.svg` (TODO) | `concepts/the-approval-envelope.md` | Propose → Pending → Approved/Rejected lifecycle |
| `diagrams/fsm-match.svg` (TODO) | `concepts/state-machines.md` | The match FSM rendered |
| `diagrams/fsm-approval.svg` (TODO) | `concepts/state-machines.md` | The approval FSM rendered |
| `diagrams/audit-log-schema.svg` (TODO) | `concepts/audit-trail.md` | ERD of `audit_events` + adjacent tables |
| `diagrams/sod-triangle.svg` (TODO) | `concepts/segregation-of-duties.md` | Requestor ≠ approver ≠ payer triangle |
| `diagrams/materiality-tiers.svg` (TODO) | `concepts/materiality.md` | T0–T3 tier matrix |
| `diagrams/multi-tz-overlap.svg` (TODO) | `concepts/multi-tz-close-overlap.md` | Three-entity overlap window diagram |
| `diagrams/anomaly-signals.svg` (TODO) | `concepts/anomaly-signals.md` | Anomaly signal flow |
| `diagrams/reasoning-replay.svg` (TODO) | `concepts/reasoning-replay.md` | Replay loop schematic |
| `diagrams/where-data-comes-from.svg` (TODO) | `concepts/where-data-comes-from.md` | Ingestion adapter shape |
| `diagrams/exceptions-recovery.svg` (TODO) | `concepts/exceptions-and-recovery.md` | Exception sweeper + recovery flow |

**Current state:** None yet shipped. Each concept page is comfortable
text-only until diagrams land; nothing breaks until a doc explicitly
embeds one.

## Tutorial GIFs

| Target file | Tutorial | Spec |
|---|---|---|
| `gifs/first-reconciliation.gif` (TODO) | `tutorials/set-up-your-first-reconciliation.md` | ~15s screen recording of `make demo` + first match |
| `gifs/approve-first-match.gif` (TODO) | `tutorials/approve-your-first-match.md` | ~15s of the approval modal |
| `gifs/write-policy-rule.gif` (TODO) | `tutorials/write-your-first-policy-rule.md` | ~20s of editing `policy.yaml` + gate refusing |
| `gifs/multi-tz-banner.gif` (TODO) | (future tutorial) | ~10s of the multi-tz overlap banner |

**Current state:** None yet shipped. Tutorials work text-only.

## Replacement workflow

When a real asset lands:

1. **Drop the file at the target path** listed above. Same filename, same
   path — no markdown changes needed.
2. **For demo videos** — record the Loom, drop the MP4 + poster PNG at
   the target paths, then replace the HTML comment with the embed
   pattern above in each referencing page (grep for `VIDEO PLACEHOLDER`).
3. **For OG cards** — let the mkdocs `social` plugin auto-generate per
   page; only ship `og-card-default.png` as the explicit fallback.
4. **For logos** — if the new logo has different aspect ratios than the
   placeholder, update the `width=` attributes in the README + index.md.
5. **Run** `mkdocs build` (or `CG_SOCIAL_CARDS=true uv run mkdocs build`
   if Cairo is installed) to confirm no references broke.

## Known issues

- **Cairo not installed locally.** The mkdocs `social` plugin can't
  generate OG card PNGs on machines without `brew install cairo pango`.
  CI handles this via apt-get. Set `CG_SOCIAL_CARDS=true` to opt in.
- **mkdocs-llmstxt + mkdocs-static-i18n warnings.** The llmstxt plugin
  logs 5 warnings per build about i18n-suffixed source files (e.g.
  `index.de.md`) that don't have generated page entries. These are
  harmless — the post-build `fix_llmstxt.py` hook rewrites all URLs to
  canonical English at the end of the build. They only block `--strict`
  mode. Upstream fix tracked at the mkdocs-llmstxt repo; in the meantime
  CI runs without `--strict`.

## Resolved

- ~~llms.txt URL locale prefix.~~ Fixed by
  `documentation/hooks/fix_llmstxt.py` post-build hook (1,990 URL
  rewrites per build).
- ~~Pre-existing `#TODO` link anchors in legacy pages.~~ Fixed in
  Phase 6 hygiene pass (Batch A).
- ~~Per-page meta descriptions missing.~~ 528/528 pages now have explicit
  frontmatter `description:` (only 15 fall back to first-paragraph
  auto-fill).
