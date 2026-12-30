"""Actor + ActorKind primitives.

Identity is bound to the MCP transport (HTTP `X-Actor-Id` header or stdio
`CLOSEGATE_ACTOR_ID` env var) — never to a tool parameter. Tools that
mutate state resolve the actor at the boundary; the LLM cannot
impersonate another actor by passing a different value to a tool call.

This module is the **typed identity primitive** for the policy package.
The persistence + auto-provisioning layer (the engine's `actor_id_var`
ContextVar + `resolve_actor()` + `ActorRepo`) lives in
`closegate_engine.mcp_server.auth`. Both layers operate on the same
:class:`Actor` shape.

Convention for actor IDs (enforced by :func:`derive_actor_kind`):

- ``human:*``  — a real human, IdP-backed (e.g. ``human:alice@yourcompany.com``)
- ``llm:*``    — an LLM session (e.g. ``llm:01HXY...`` where the suffix is the session ULID)
- ``engine:*`` — a closegate-internal engine actor (e.g. ``engine:v1``,
  ``engine:auto-confirm``, ``engine:sweeper``)
- ``service:*`` — an external service asking the tool-call gate about its own
  sensitive actions (e.g. ``service:voicegate-api``); not an MCP actor

Anything else is rejected — closegate wants explicit, prefixed identity.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel


class ActorKind(str, Enum):
    """The actor categories closegate distinguishes."""

    HUMAN = "human"
    ENGINE = "engine"
    LLM = "llm"
    SERVICE = "service"


class Actor(BaseModel):
    """An actor record. Identity is the audit-relevant primary key.

    - ``id`` is the prefixed identifier used in audit rows + SoD checks.
    - ``kind`` is derived from the prefix; stored explicitly because some
      callers (the gate) only ever see the Actor, not the raw id string.
    - ``display_name`` is human-readable for UI rendering; defaults to ``id``.
    """

    id: str
    kind: ActorKind
    display_name: str

    @property
    def is_human(self) -> bool:
        return self.kind == ActorKind.HUMAN

    @property
    def is_engine(self) -> bool:
        return self.kind == ActorKind.ENGINE

    @property
    def is_llm(self) -> bool:
        return self.kind == ActorKind.LLM

    @property
    def is_service(self) -> bool:
        return self.kind == ActorKind.SERVICE


# ---------------------------------------------------------------------------
# Identity-prefix derivation
# ---------------------------------------------------------------------------


_PREFIX_TO_KIND: dict[str, ActorKind] = {
    "human:": ActorKind.HUMAN,
    "llm:": ActorKind.LLM,
    "engine:": ActorKind.ENGINE,
    "service:": ActorKind.SERVICE,
}


def derive_actor_kind(actor_id: str) -> ActorKind:
    """Infer :class:`ActorKind` from the id prefix.

    Raises :class:`ValueError` if the id has no recognised prefix —
    closegate does not allow ambiguous identity. Adopters who need a new
    actor category should add a new prefix here rather than reusing one of
    the existing kinds.
    """
    for prefix, kind in _PREFIX_TO_KIND.items():
        if actor_id.startswith(prefix):
            return kind
    raise ValueError(
        f"Actor id {actor_id!r} has no known kind prefix "
        f"(expected one of {sorted(_PREFIX_TO_KIND.keys())!r})"
    )


def actor_from_id(actor_id: str, *, display_name: str | None = None) -> Actor:
    """Construct an :class:`Actor` from a prefixed id.

    Convenience for callers that only have the id string — the engine's
    auth layer does this on every MCP request.
    """
    return Actor(
        id=actor_id,
        kind=derive_actor_kind(actor_id),
        display_name=display_name or actor_id,
    )


# ---------------------------------------------------------------------------
# SoD primitive
# ---------------------------------------------------------------------------


def violates_sod(*, proposer_id: str, confirmer_id: str) -> bool:
    """The defining segregation-of-duties check.

    Returns True if the proposer and confirmer are the same actor —
    meaning the requested mutation should be blocked. Symmetric: the
    rule doesn't care which side is "first".
    """
    return proposer_id == confirmer_id


def violates_dual_human(
    *,
    first_actor_id: str,
    first_actor_kind: ActorKind | str,
    second_actor_id: str,
    second_actor_kind: ActorKind | str,
) -> bool:
    """The T3 dual-human check.

    Returns True if the requested transition does NOT satisfy "two
    distinct humans": either actor is non-human, OR they are the same
    person. Used by the FSM `requires_distinct_human` flag for T3
    transitions (period reopen, exception manager-resolve).
    """
    first_kind = (
        first_actor_kind if isinstance(first_actor_kind, ActorKind) else ActorKind(first_actor_kind)
    )
    second_kind = (
        second_actor_kind
        if isinstance(second_actor_kind, ActorKind)
        else ActorKind(second_actor_kind)
    )
    if first_kind != ActorKind.HUMAN or second_kind != ActorKind.HUMAN:
        return True
    return first_actor_id == second_actor_id
