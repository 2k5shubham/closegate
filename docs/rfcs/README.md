# closegate RFCs

This directory holds the framework's request-for-comments archive — the
slow, high-care lane for changes that touch the public API, the
`policy.yaml` schema, the SoD model, the audit-log shape, or anything
else that adopters depend on.

## Process

1. Open a PR adding `docs/rfcs/NNNN-your-title.md`. Use the
   [template](0000-template.md). NNNN is the next free number; pad
   with leading zeros.
2. Discuss in the PR. Champion responds to review comments; revise
   in-place.
3. Maintainer assigns a stage (1-5) per the
   [Astro stage model](https://github.com/withastro/roadmap).
4. Final-comment-period of 14 days at stage 3.
5. Stage 4 (Accepted): RFC merges to `main`; an implementation issue
   opens.
6. Stage 5 (Shipped): release notes link to the RFC.

## What needs an RFC

| ✅ RFC required | ❌ RFC not required |
|---|---|
| New `policy.yaml` field | Bug fixes |
| Renaming or removing a public API | Documentation improvements |
| New top-level package | Adapter scaffolds following the existing pattern |
| Changing the audit-log row shape | Adding tests |
| New tier semantics (T0-T3 changes) | Lint rule additions |
| Changing the SoD model | Refactors that preserve the public API |
| New FSM (workflow / payment / etc.) | Internal helpers |

When in doubt, open an issue first asking "does this need an RFC?".
The maintainer will say yes or no; the cost of a quick conversation
beats the cost of writing an RFC for a routine change.

## Active RFCs

- [`0001-policy-yaml-schema.md`](0001-policy-yaml-schema.md) — `policy.yaml` schema versioning + migration contract (Accepted)

## See also

- [`CONTRIBUTING.md`](../../CONTRIBUTING.md) — overall contribution guide
- [`docs/adr/`](../adr/) — architecture decision records (one-shot
  decisions; RFCs are forward-looking proposals)
- [`ROADMAP.md`](../../ROADMAP.md) — public roadmap + versioning policy
