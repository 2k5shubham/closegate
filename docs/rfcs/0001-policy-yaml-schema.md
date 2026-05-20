# RFC 0001 — `policy.yaml` schema versioning + migration contract

- **Stage:** 4 / Accepted (codified in the v0.1 release)
- **Champion:** maintainer
- **Status:** Accepted
- **Implements:** the canonical `policy.yaml` shape v1.1

## Summary

Codify `policy.yaml` as a **versioned contract** between the closegate
framework and adopters. Every breaking change to the schema ships with
a registered migration in
[`closegate_policy.migrations`](../../packages/closegate_policy/src/closegate_policy/migrations.py)
so adopters never hand-edit their YAML to track upstream changes.

This is RFC 0001 — the first RFC, intentionally meta. It pins the
process all subsequent RFCs depend on.

## Motivation

`policy.yaml` is the artifact every audit committee signs off on. If
the schema changes between releases without a migration path, two bad
things happen:

1. Adopters upgrade closegate, the engine refuses to load their
   policy, and they lose a close-week to YAML triage.
2. Adopters skip the upgrade, fall behind on security fixes, and
   eventually run an unmaintained version against real audit data.

Both outcomes erode the trust the policy gate is supposed to earn.
The fix is to treat the schema like a public API: bump the version,
ship a migration, document the change.

## Detailed design

### 1. Every `policy.yaml` carries a `version` field

```yaml
version: "1.1"
description: "..."
```

The framework reads `version` first; if the file is older than the
running framework's `latest_version()`, the engine refuses to start
and prints the exact `closegate-engine policy-migrate` command to
upgrade it.

### 2. Migrations are registered, not ad-hoc

```python
# closegate_policy/migrations.py
register(Migration(
    from_version="1.1",
    to_version="1.2",
    description="Renamed `materiality_threshold_usd` → `materiality_threshold`",
    apply=_migrate_1_1_to_1_2,
))
```

The walker chains them: a v1.0 file upgrades to v1.3 by running 1.0→1.1
→1.2→1.3 in order, deterministically.

### 3. Every migration is idempotent

Re-running on an already-upgraded file is a no-op. Tested via
`test_migrate_at_latest_is_noop` and `test_migrate_twice_produces_same_result`
in `packages/closegate_policy/tests/test_migrations.py`.

### 4. Backups are mandatory

`migrate_file` writes a `.v<from>.bak` next to the original before
overwriting. Adopters who don't trust the codemod can diff the two.

### 5. The CLI surfaces this as `closegate-engine policy-migrate`

```sh
closegate-engine policy-migrate path/to/policy.yaml --dry-run
closegate-engine policy-migrate path/to/policy.yaml
```

`--dry-run` is the encouraged first step — print the diff, then
re-run without `--dry-run` to apply.

## Alternatives considered

### Schema-less / "we'll figure it out per release"

Rejected. The `policy.yaml` is the artifact most likely to outlive the
software around it; a missing migration story turns every minor bump
into a manual spreadsheet exercise for adopters.

### JSON Schema with hand-written upgrades

Rejected as the *primary* mechanism: adopters write YAML, not JSON,
and JSON Schema has no migration language. A future RFC may add JSON
Schema as a *validation* layer alongside this codemod.

### Per-installation schema-version negotiation

Rejected as overkill for the alpha-and-beyond timescale. If we ever
support multi-version concurrent ingestion (e.g. agentic clients
running against different schema versions), revisit.

## Drawbacks

- **Maintenance load.** Every breaking schema change requires a
  migration. We accept this as the cost of a stable adopter contract.
- **Migration logic complexity.** A poorly written migration can
  silently corrupt a customized policy. Every migration ships with a
  test in `test_migrations.py` that exercises the customization
  preservation path.
- **YAML round-trip loses comments.** PyYAML doesn't preserve
  comments. The migration framework writes a `.bak`; adopters who care
  about comments either install `ruamel.yaml` and override the loader,
  or hand-merge after the fact. Documented in the codemod docstring.

## Adoption strategy

- v0.1 ships with the migration framework + the `1.0 → 1.1` migration
  + `closegate-engine policy-migrate` CLI.
- Future schema changes follow this RFC. A migration that *removes* a
  field must wait two minor releases (deprecation in N, removal in
  N+2) so adopters have a window to address downstream uses.
- The `documentation/reference/policy-yaml-reference.md` page is the
  authoritative human-readable schema; every accepted RFC that touches
  `policy.yaml` updates it as part of the implementation PR.

## Unresolved questions

- **Multi-tenant config.** When `policy.yaml` evolves per-entity in a
  holdco context, how do migrations cascade? Probably needs its own
  RFC once the holdco use case has more adopters.
- **Schema-version pinning by integration.** If an external service
  reads our `policy.yaml`, should we pin the schema version per-
  integration? Out of scope for this RFC; tracked separately.

## See also

- [`docs/rfcs/0000-template.md`](0000-template.md) — RFC template
- [`packages/closegate_policy/src/closegate_policy/migrations.py`](../../packages/closegate_policy/src/closegate_policy/migrations.py) — implementation
- [`documentation/reference/policy-yaml-reference.md`](../../documentation/reference/policy-yaml-reference.md) — adopter-facing reference
- [`docs/DEPRECATION.md`](../DEPRECATION.md) — global deprecation policy; the
  two-minor-release window referenced above is defined there
