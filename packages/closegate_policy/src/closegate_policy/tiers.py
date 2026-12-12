"""Tier-based automation routing.

Every tool, FSM transition, and gate decision in closegate is tagged with a
tier from this module. The tier determines what the gate does — auto-allow,
require human approval, require dual approval, or deny outright.

This is the single most important contract in the framework. The four tiers
map directly to NIST AI RMF Agentic Profile reversibility classification.

| Tier | Name                          | Default route                       |
|------|-------------------------------|-------------------------------------|
| T0   | read-only / propose           | always auto                         |
| T1   | reversible, below materiality | auto with audit (override possible) |
| T2   | reversible, above materiality | HITL required                       |
| T3   | irreversible / systemic       | dual HITL                           |

Why: this is the OSS contribution every commercial vendor builds privately
and never publishes. Shipping it as a standard schema (`policy.yaml`) +
reference enforcer (`closegate_policy.gate`) is what makes closegate a
framework rather than a demo.

Usage:

    from closegate_policy.tiers import Tier, register_tool

    @register_tool(tier=Tier.T1, idempotency_scope="(match_id, version)")
    def reject_match(match_id: str, version: int, ...) -> ...:
        ...

    # Lookup at runtime
    info = get_tool_info("reject_match")
    assert info.tier is Tier.T1
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any, TypeVar


class Tier(str, Enum):
    """Automation routing tier.

    String-valued for clean YAML/JSON serialization in policy files.
    """

    T0 = "T0"  # Read-only / propose. No state mutation.
    T1 = "T1"  # Reversible, below materiality. Auto with audit.
    T2 = "T2"  # Reversible, above materiality. HITL required.
    T3 = "T3"  # Irreversible / systemic. Dual HITL required.

    @property
    def description(self) -> str:
        return {
            Tier.T0: "read-only / propose",
            Tier.T1: "reversible, below materiality",
            Tier.T2: "reversible, above materiality",
            Tier.T3: "irreversible / systemic",
        }[self]

    @property
    def requires_human(self) -> bool:
        """Does this tier require a human in the loop by default?"""
        return self in {Tier.T2, Tier.T3}

    @property
    def requires_dual_approval(self) -> bool:
        """Does this tier require two distinct human actors?"""
        return self is Tier.T3


@dataclass(frozen=True)
class ToolInfo:
    """Metadata recorded about a tool when it's registered.

    `idempotency_scope` is a free-form description of which arg fields together
    form the idempotency key (e.g. "(session_id, tool_call_id)" or
    "(adapter, source_id, source_fingerprint)"). Documented for auditors and
    used by the gate's idempotency table to dedupe replays.
    """

    name: str
    tier: Tier
    idempotency_scope: str | None = None
    description: str | None = None
    audit_template: str | None = None


# Module-level registry. Plain dict because the registry is read-only after
# module import; thread-safety is not a concern.
_REGISTRY: dict[str, ToolInfo] = {}


F = TypeVar("F", bound=Callable[..., Any])


def register_tool(
    *,
    tier: Tier,
    idempotency_scope: str | None = None,
    description: str | None = None,
    audit_template: str | None = None,
) -> Callable[[F], F]:
    """Decorator that registers a callable in the tool registry with its tier.

    The decorated function is returned unchanged — registration is a side
    effect. Re-registering the same name with identical fields is allowed
    (idempotent for module reloads); conflicts raise.
    """

    def decorate(fn: F) -> F:
        name = fn.__name__
        info = ToolInfo(
            name=name,
            tier=tier,
            idempotency_scope=idempotency_scope,
            description=description or (fn.__doc__ or "").strip().splitlines()[0]
            if fn.__doc__
            else None,
            audit_template=audit_template,
        )
        existing = _REGISTRY.get(name)
        if existing is not None and existing != info:
            raise ValueError(
                f"Tool {name!r} already registered with different metadata: "
                f"existing={existing}, new={info}"
            )
        _REGISTRY[name] = info
        return fn

    return decorate


def get_tool_info(name: str) -> ToolInfo:
    """Look up registered tool metadata. Raises KeyError if unknown.

    The gate calls this on every tool invocation to determine routing.
    Unregistered tools default to T2 in the gate (fail-safe), but the gate
    also surfaces a warning so the missing registration is visible.
    """
    info = _REGISTRY.get(name)
    if info is None:
        raise KeyError(
            f"Tool {name!r} is not registered. Add @register_tool(tier=...) at "
            f"the function definition site."
        )
    return info


def list_registered_tools() -> list[ToolInfo]:
    """All currently registered tools, sorted by name. Useful for docs builds."""
    return sorted(_REGISTRY.values(), key=lambda t: t.name)


def reset_registry_for_tests() -> None:
    """Clear the registry. **Tests only** — production should never call this."""
    _REGISTRY.clear()
