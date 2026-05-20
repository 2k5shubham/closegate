"""Append-only audit primitives + subscriber registry.

> **M0.4 status.** The persistence layer for `audit_events` lives in
> `closegate_engine.store.repos.AuditRepo` (SQLite-backed, append-only via
> `BEFORE UPDATE`/`BEFORE DELETE` triggers). This module is the **subscriber
> registry**: how downstream code reacts to gate decisions without coupling
> to the engine's storage.
>
> The full lift of AuditRepo into this module — the hash-chained event,
> the immutable-WORM secondary writer, the cross-process tamper-evidence
> — lands in M2.

## What this module does today

A pub-sub primitive for audit events. Engine code calls
:func:`emit` on every gate decision; subscribers registered via
:func:`subscribe` receive the event and react (send a Slack message,
fire a metric, sync to a downstream system, etc.).

## What it deliberately does *not* do

- Storage. The engine already writes to SQLite via AuditRepo; this
  registry is for downstream side-effects on top of that.
- Replay. The audit log itself is the source of truth; subscribers
  fire forward-only.
- Synchronous failure propagation. A subscriber that raises does not
  affect the gate decision — it's logged and surfaced as an exception
  envelope.

## Usage

    from closegate_policy.audit import AuditEvent, subscribe

    def on_violation(event: AuditEvent) -> None:
        if event.event_type == "POLICY_VIOLATION":
            send_slack(f"🚨 gate violation: {event.payload['rule_text']}")

    subscribe(on_violation)

    # Inside the engine's gate(), after writing to AuditRepo:
    from closegate_policy.audit import emit, AuditEvent
    emit(AuditEvent(
        ts="2026-04-30T15:30:00+00:00",
        actor_id="human:alice",
        event_type="POLICY_VIOLATION",
        match_id="MATCH-2026-04-0042",
        rule_text=clause.rule_text,
        rule_source=clause.rule_source,
        payload={...},
    ))
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("closegate_policy.audit")


# ---------------------------------------------------------------------------
# Event shape
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AuditEvent:
    """An audit event delivered to subscribers.

    Mirrors the shape persisted by `closegate_engine.store.repos.AuditRepo`
    but lives in `closegate_policy` so subscribers can import it without a
    back-dep on the engine.

    All timestamps are ISO 8601 strings with explicit offset.
    """

    ts: str
    actor_id: str
    event_type: str
    match_id: str | None = None
    entry_id: str | None = None
    before_state: str | None = None
    after_state: str | None = None
    rationale: str | None = None
    rule_text: str | None = None
    rule_source: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Subscriber registry
# ---------------------------------------------------------------------------


Subscriber = Callable[[AuditEvent], None]

_SUBSCRIBERS: list[Subscriber] = []


def subscribe(fn: Subscriber) -> Subscriber:
    """Register a callable to receive every audit event.

    Returns the callable unchanged so it can be used as a decorator::

        @subscribe
        def my_alert(event: AuditEvent) -> None:
            ...

    Re-subscribing the same callable is idempotent (deduped by identity).
    """
    if fn not in _SUBSCRIBERS:
        _SUBSCRIBERS.append(fn)
    return fn


def unsubscribe(fn: Subscriber) -> bool:
    """Remove a previously-registered subscriber. Returns True if removed."""
    try:
        _SUBSCRIBERS.remove(fn)
        return True
    except ValueError:
        return False


def emit(event: AuditEvent) -> None:
    """Deliver `event` to every subscriber.

    Subscriber failures are caught + logged but do not propagate — the
    gate decision must not be affected by a downstream side-effect
    failure. Errors are visible in the standard logging stream under
    ``closegate_policy.audit``.
    """
    for fn in list(_SUBSCRIBERS):
        try:
            fn(event)
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "audit subscriber %r raised on event %s: %s",
                getattr(fn, "__qualname__", repr(fn)),
                event.event_type,
                exc,
            )


def reset_subscribers_for_tests() -> None:
    """Clear the subscriber registry. **Tests only.**"""
    _SUBSCRIBERS.clear()
