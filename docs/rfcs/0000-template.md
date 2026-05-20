# RFC NNNN — <one-line title>

- **Stage:** 1 / Proposal
- **Champion:** @your-github-handle
- **Status:** Draft · Active · Accepted · Rejected · Withdrawn · Superseded
- **PR:** <link to the PR introducing this RFC>
- **Implementation issue:** <link to the implementation tracking issue, once accepted>

## Summary

One paragraph. What is this proposal? If a reader stops here, they
should know whether to keep reading.

## Motivation

What problem does this solve, for whom? Concrete user / operator
stories beat abstract framing.

If this is a breaking change, name the breakage explicitly here — not
buried in "drawbacks."

## Detailed design

The core of the RFC. Walk through the proposed change at the
abstraction level needed to evaluate it. Include:

- New / changed APIs (function signatures, schema fields, CLI flags)
- New / changed config (`policy.yaml` keys, env vars)
- New / changed data shapes (SQLite columns, MCP tool payloads)
- Migration path for existing adopters (a `closegate-engine
  policy-migrate` step is preferred)
- Concrete examples — short but realistic

Be explicit about scope boundaries: what this RFC does **not** propose.

## Alternatives considered

The 2-3 designs you ruled out, and why. Avoid the empty "we considered
nothing else" — rejecting alternatives is most of the design work.

## Drawbacks

What's the cost of accepting this? Maintenance, performance,
complexity, audit-surface, learning curve. Don't downplay; the
maintainer needs the unvarnished list.

## Adoption strategy

If accepted, who has to do what? Specifically:

- Does this require a `policy.yaml` migration? Author the migration
  in [`closegate_policy/migrations.py`](../../packages/closegate_policy/src/closegate_policy/migrations.py)
  as part of the implementation PR.
- Does this break existing adopters? Communicate via
  [`ROADMAP.md`](../../ROADMAP.md) deprecation policy.
- Does this need a docs-site update? Which pages?
- Does this need a new test category?

## Unresolved questions

What's still ambiguous? An accepted RFC is *not* expected to answer
every question; the spirit is "we agree this is the direction; the
unknowns are tractable."

## Stages

closegate's RFC process tracks the
[Astro stage model](https://github.com/withastro/roadmap):

| Stage | What it means |
|---|---|
| 1 / Proposal | Open PR with this template filled. Discussion in PR comments. |
| 2 / Exploration | Champion + maintainer agree this is worth deeper exploration. PR stays open while a prototype lands behind a feature flag. |
| 3 / RFC | The detailed design has firmed up. Final round of community comment (typically 14 days). |
| 4 / Accepted | Maintainer approves; an implementation issue is opened. RFC moves to `accepted/`. |
| 5 / Shipped | Implementation PR lands; release notes link back to the RFC. |
| Rejected | Maintainer declines with rationale; RFC moves to `rejected/`. |

Most RFCs sit in stage 1-2 for weeks. That's intentional — the cost of
shipping a bad chokepoint outweighs the cost of a slow process.
