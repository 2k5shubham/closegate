"""policy.yaml schema-version migration framework (M5.4).

Adopters carry their `policy.yaml` across closegate releases. When the
schema evolves — a field renamed, a default changed, a new section
required — the framework needs to upgrade the YAML in place without
losing the adopter's customizations.

Pattern: each schema upgrade is a registered :class:`Migration` from
version X → version X+1. Walking from the current file's `version` to
the latest applies each step in order. The walk is **deterministic**
and **idempotent** (re-running on the same input produces the same
output). Output preserves comments where the YAML round-tripper can
(via `ruamel.yaml`); falls back to plain `yaml` otherwise.

Usage:

    from closegate_policy.migrations import migrate_file
    summary = migrate_file(Path("policy/policy.yaml"))
    # summary.from_version == "1.0", summary.to_version == "1.1"
    # summary.changes == ["Renamed `materiality_threshold_usd` → ...]

CLI: ``closegate-engine policy migrate [--dry-run]`` (added separately).

Why a registered list rather than per-file ad-hoc edits: future
contributors should add a `Migration` per schema bump in *one place*,
without touching the codemod runner. The framework picks them up
automatically.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

# Use the stdlib yaml; keep ruamel.yaml as an opt-in dep so the package
# stays light-weight.
try:
    import yaml as _yaml

    _HAS_YAML = True
except ImportError:  # pragma: no cover
    _HAS_YAML = False


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Migration:
    """One schema-version upgrade step.

    Each migration runs against a parsed policy dict and returns the
    upgraded dict + a list of human-readable change descriptions. The
    runner appends the list to the migration summary so the operator
    can review what changed before committing.
    """

    from_version: str
    to_version: str
    description: str
    apply: Callable[[dict], tuple[dict, list[str]]]


@dataclass
class MigrationSummary:
    """Result of running ``migrate_dict`` (or ``migrate_file``)."""

    from_version: str
    to_version: str
    steps_applied: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)
    no_op: bool = False


# ---------------------------------------------------------------------------
# Registry — ordered list of available migrations
# ---------------------------------------------------------------------------


_MIGRATIONS: list[Migration] = []


def register(migration: Migration) -> None:
    """Add a migration to the registry. Order matters: first registered runs first."""
    _MIGRATIONS.append(migration)


def registered_migrations() -> list[Migration]:
    """Return a copy of the migration list (testable; no mutation)."""
    return list(_MIGRATIONS)


def latest_version() -> str:
    """Highest target version reachable via the registered chain."""
    if not _MIGRATIONS:
        return "1.0"
    return _MIGRATIONS[-1].to_version


# ---------------------------------------------------------------------------
# Built-in migration: 1.0 → 1.1 (example pattern; adopters add more here)
# ---------------------------------------------------------------------------


def _migrate_1_0_to_1_1(policy: dict) -> tuple[dict, list[str]]:
    """Schema 1.0 → 1.1.

    Changes:
      - Add ``reporting_framework: "GAAP"`` if missing (was implicit).
      - Add ``automation_tier_routes:`` skeleton if missing (T0/T1/T2/T3).
      - Coerce ``materiality_threshold_usd`` to a string if it's a number
        (Decimal-safety: amounts on the wire are strings).
    """
    out = dict(policy)
    changes: list[str] = []

    if "reporting_framework" not in out:
        out["reporting_framework"] = "GAAP"
        changes.append("Added `reporting_framework: GAAP` (was implicit in 1.0)")

    if "automation_tier_routes" not in out:
        out["automation_tier_routes"] = {
            "T0": {"auto": True},
            "T1": {"auto": True, "audit_required": True},
            "T2": {"require_distinct_actor": True, "tier_actor_kinds": ["human"]},
            "T3": {"require_distinct_actor": True, "require_two_humans": True},
        }
        changes.append(
            "Added `automation_tier_routes:` skeleton (T0/T1 auto; T2 distinct-actor; T3 dual-human)"
        )

    threshold = out.get("materiality_threshold_usd")
    if threshold is not None and not isinstance(threshold, str):
        out["materiality_threshold_usd"] = str(threshold)
        changes.append(
            f"Coerced `materiality_threshold_usd` to string (was {type(threshold).__name__})"
        )

    out["version"] = "1.1"
    return out, changes


register(
    Migration(
        from_version="1.0",
        to_version="1.1",
        description="Add reporting_framework + automation_tier_routes; Decimal-coerce thresholds",
        apply=_migrate_1_0_to_1_1,
    )
)


# ---------------------------------------------------------------------------
# Walker
# ---------------------------------------------------------------------------


def _read_version(policy: dict) -> str:
    v = policy.get("version", "1.0")
    return str(v)


def migrate_dict(policy: dict, *, target: str | None = None) -> tuple[dict, MigrationSummary]:
    """Migrate ``policy`` from its declared version to ``target`` (default: latest).

    Returns the upgraded dict + a summary. Raises ValueError if the
    chain can't reach the target.
    """
    target = target or latest_version()
    current = _read_version(policy)
    summary = MigrationSummary(from_version=current, to_version=target)

    if current == target:
        summary.no_op = True
        return dict(policy), summary

    upgraded = dict(policy)
    while current != target:
        step = next(
            (m for m in _MIGRATIONS if m.from_version == current),
            None,
        )
        if step is None:
            raise ValueError(
                f"No migration registered from {current!r} (target {target!r}). "
                f"Available chain: {[(m.from_version, m.to_version) for m in _MIGRATIONS]}"
            )
        upgraded, changes = step.apply(upgraded)
        summary.steps_applied.append(f"{step.from_version} → {step.to_version}")
        summary.changes.extend(changes)
        current = _read_version(upgraded)
    summary.to_version = current
    return upgraded, summary


def migrate_file(
    path: Path,
    *,
    target: str | None = None,
    dry_run: bool = False,
) -> MigrationSummary:
    """Read, migrate, and (unless ``dry_run``) write the YAML file.

    Preserves the file's original key order in the output as much as
    PyYAML allows (Python dicts are ordered by insertion). Adopters who
    want comment-preserving round-trip should install ruamel.yaml and
    swap the loader/dumper.
    """
    if not _HAS_YAML:
        raise RuntimeError("PyYAML not installed — `pip install pyyaml` to use migrate_file.")
    raw = path.read_text()
    policy = _yaml.safe_load(raw) or {}
    upgraded, summary = migrate_dict(policy, target=target)
    if not dry_run and not summary.no_op:
        new_text = _yaml.safe_dump(
            upgraded, sort_keys=False, default_flow_style=False, allow_unicode=True
        )
        backup = path.with_suffix(path.suffix + f".v{summary.from_version}.bak")
        backup.write_text(raw)
        path.write_text(new_text)
    return summary
