# Deprecation policy

This document is closegate's contract with adopters about how breaking
changes are communicated and how long the old behavior keeps working
after a replacement ships.

The model below mirrors Pydantic / FastAPI's pre-1.0 cadence — those
frameworks have settled the trade-off between forward progress and
adopter pain, and closegate adopts the same shape so finance teams
already familiar with that ecosystem don't have to learn a new one.

## Scope

This policy covers the **public** surface of:

- `closegate_policy` — gate, FSMs, calendars, money/time primitives,
  the `policy.yaml` schema, the migrations framework.
- `closegate_engine` — MCP tools and resources listed in `mcp/server.json`,
  the agent HTTP endpoints under `closegate_agent`, the CLI commands
  exposed by `closegate-engine`.
- `closegate-policy` Python API surfaces re-exported from the package
  `__init__`.

Anything starting with `_` (underscore), anything under a module path
containing `_internal`, and anything in `tests/` is **not** part of the
public surface and may change without warning.

## Version cadence (pre-1.0)

Per [ROADMAP.md](../ROADMAP.md):

- `0.x.y` releases. `x` is the minor; `y` is the patch.
- **Patch releases (`y`)** — additive only. No removals, no renames, no
  behavior changes that break existing callers.
- **Minor releases (`x`)** — may contain breaking changes, but only when
  they were warned in the prior minor release. See "deprecation window"
  below.

The first `1.0.0` ships when:
1. The MCP tool surface has been stable for two consecutive minor
   releases.
2. The `policy.yaml` schema has not changed shape in the last minor.
3. The HITL UX (M2) has shipped and been used by at least one external
   pilot.

Post-1.0, semver is strict: breaking changes wait for the next major.

## Deprecation window

When we plan to remove or rename something:

1. **Release N**: the replacement ships. The old API still works but
   emits a `DeprecationWarning` with the replacement path, the release
   it lands in, and a link to the migration note.
2. **Release N+1**: the old API still works. The warning escalates to
   include a removal date.
3. **Release N+2**: the old API is removed. The migration note is
   archived under `docs/migrations/`.

In other words: **two minor releases of warning before a breaking
removal**. A finance team that pins to `closegate-policy==0.7.X` has
through 0.8 (warnings) and 0.9 (loud warnings) before 0.10 removes
the deprecated surface. That's roughly 6 months of runway at our
current release cadence (~2 months between minors).

## Exceptions to the deprecation window

Three narrow categories ship without the two-minor window:

1. **Security fixes.** When the fix is itself the breaking change
   (e.g. tightening a gate clause), the patch release notes call this
   out explicitly. Adopters who can't take the fix get a written
   workaround in the same release notes.
2. **Bug fixes where the prior behavior was wrong.** If `add_amounts`
   was returning the sum truncated rather than half-even-rounded, the
   fix is a behavior change — but the prior behavior was a bug, so we
   ship the fix and document it in the changelog under "Bug fixes" not
   "Breaking changes."
3. **`internal_*` modules** which were never part of the public
   surface. Adopters who depended on them did so against the
   underscore convention and at their own risk.

For all three categories the changelog explicitly notes "no
deprecation window" and explains why.

## `policy.yaml` schema

Schema changes follow the same window. The migration framework lives
at `closegate_policy.migrations`:

```bash
closegate-engine policy-migrate path/to/policy.yaml --dry-run
```

Each schema bump registers a `Migration` from version N → N+1; the
walker chains them so adopters on any prior version can upgrade in
one command. See `docs/rfcs/0001-policy-yaml-schema.md` for the
schema-evolution governance.

## How to suggest a deprecation

File an issue using the `deprecation-proposal` label. Include:

1. What you'd remove or rename.
2. Why (the API is confusing, the function is unused, a better
   alternative exists).
3. The replacement and the migration path.
4. Anyone currently relying on the surface (search GitHub code
   search + announce in Discussions before filing).

Maintainers reply within one release cycle.

## Long-term support after 1.0

`1.0.0` will be accompanied by an LTS branch promise: every
`X.Y.0` release maintains a security-fix branch for at least one year
after the next minor ships. The exact mechanics (which branches get
LTS, who maintains them) land in the 1.0 announcement post.

Until then, pre-1.0 means: pin tight, read the changelog every minor,
and use `closegate-engine policy-migrate` after every upgrade.

## See also

- [ROADMAP.md](../ROADMAP.md) — pre-1.0 cadence + which milestones gate 1.0
- [docs/rfcs/0001-policy-yaml-schema.md](rfcs/0001-policy-yaml-schema.md) — schema-evolution governance
- [closegate_policy.migrations](https://github.com/esploro-group/closegate/blob/main/packages/closegate_policy/src/closegate_policy/migrations.py) — the codemod registry
