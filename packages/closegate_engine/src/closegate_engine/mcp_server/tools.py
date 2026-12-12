"""MCP tool surface — thin wrappers over ReconciliationService.

Tools never accept actor_id as a payload field. The actor is bound by the
transport (HTTP header or stdio env var) and resolved via auth.resolve_actor().

Mutating tools that fail policy return a structured envelope rather than
raising — the LLM should see the rule text and act on it.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from closegate_policy.tiers import Tier, register_tool

from closegate_engine.domain.errors import PolicyViolation
from closegate_engine.domain.models import MatchType
from closegate_engine.engine.service import ReconciliationService
from closegate_engine.mcp_server.auth import resolve_actor

# Module-level @register_tool calls record each tool's tier in the closegate_policy
# registry. The gate consults this registry to route mutations (T0/T1 auto;
# T2 surfaces approval envelope; T3 requires dual-HITL). Tier assignments below
# mirror docs/03-engine-and-policy.md.


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(period, adapter, source_fingerprint)",
    description="Run the deterministic matching pipeline and persist proposals.",
    audit_template="run_recon_pass",
)
def _tag_run_recon_pass() -> None:
    """Read + propose only — no state mutation reaches the gate via this tool."""


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(gl_entry_id, sl_entry_ids)",
    description="Propose a match (LLM or human source). Always PROPOSED_MATCH.",
    audit_template="propose_match",
)
def _tag_propose_match() -> None:
    """Propose-only; SoD + materiality enforced on the eventual confirm."""


@register_tool(
    tier=Tier.T2,
    idempotency_scope="(match_id, version)",
    description="Confirm a proposed match. SoD + materiality routed by gate.",
    audit_template="confirm_match",
)
def _tag_confirm_match() -> None:
    """T2: above-materiality requires HITL; sensitive accounts forced human."""


@register_tool(
    tier=Tier.T1,
    idempotency_scope="(match_id, version)",
    description="Reject a proposed match. Frees entries back to UNMATCHED.",
    audit_template="reject_match",
)
def _tag_reject_match() -> None:
    """T1 — reversible (entry returns to UNMATCHED); rationale required for engine-source."""


@register_tool(
    tier=Tier.T1,
    idempotency_scope="(entry_id, rationale)",
    description="Mark an unmatched GL entry as EXCEPTION with a recorded rationale.",
    audit_template="flag_exception",
)
def _tag_flag_exception() -> None:
    """T1 — reversible by re-investigation."""


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(entry_id)",
    description="Read-only near-miss enumeration for a given entry.",
    audit_template="investigate_exception",
)
def _tag_investigate_exception() -> None:
    """T0 — purely read; appears in audit only for traceability."""


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(account_code, as_of)",
    description="Read-only synthesis of state suitable for audit review.",
    audit_template="generate_close_summary",
)
def _tag_generate_close_summary() -> None:
    """T0 — aggregation only."""


@register_tool(
    tier=Tier.T1,
    idempotency_scope="(match_id, escalated_by, escalated_to)",
    description="Escalate a proposed match to a (named or any) manager. Metadata only — the resolution still goes through the gate.",
    audit_template="escalate_match",
)
def _tag_escalate_match() -> None:
    """T1 — reversible by withdrawing; doesn't itself confirm anything."""


@register_tool(
    tier=Tier.T0,
    idempotency_scope="(escalated_to)",
    description="List PENDING escalations addressed to the given approver (or all).",
    audit_template="list_pending_escalations",
)
def _tag_list_pending_escalations() -> None:
    """T0 — read-only."""


@register_tool(
    tier=Tier.T1,
    idempotency_scope="(escalation_id, resolution)",
    description="Resolve a PENDING escalation as confirm / reject / withdraw. SoD: only the named approver (or the originator on withdraw) may act.",
    audit_template="resolve_escalation",
)
def _tag_resolve_escalation() -> None:
    """T1 — reversible only via further state mutation on the linked match."""


# Boundary rounding: amounts on the wire are quantized to currency precision
# (USD = 2dp by default; the diff field shows up to 4dp for sub-cent FX/rounding
# differences) and serialized as JSON strings to round-trip safely.
_USD_DP = Decimal("0.01")
_DIFF_DP = Decimal("0.0001")


def _money_str(value: Decimal | None, dp: Decimal = _USD_DP) -> str | None:
    if value is None:
        return None
    return str(value.quantize(dp, rounding=ROUND_HALF_EVEN))


def _violation_envelope(exc: PolicyViolation, *, actor_id: str) -> dict[str, Any]:
    """Standard shape for a policy_violation envelope."""
    return {
        "policy_violation": {
            "reason": exc.reason,
            "rule_text": exc.rule_text,
            "rule_source": exc.rule_source,
            "actor": actor_id,
        }
    }


def _approval_envelope(clause, match) -> dict[str, Any]:
    """Standard shape for a requires_human_approval response."""
    return {
        "requires_human_approval": True,
        "policy_violation": clause.to_payload(),
        "match": {
            "id": match.id,
            "gl_entry_id": match.gl_entry_id,
            "sl_entry_ids": match.sl_entry_ids,
            "match_type": match.match_type.value,
            "amount_usd": _money_str(match.amount_usd),
            "amount_diff": _money_str(match.amount_diff, _DIFF_DP),
            "source": match.source.value,
            "state": match.state.value,
        },
    }


def _match_summary(m) -> dict[str, Any]:
    return {
        "id": m.id,
        "gl_entry_id": m.gl_entry_id,
        "sl_entry_ids": m.sl_entry_ids,
        "match_type": m.match_type.value,
        "source": m.source.value,
        "state": m.state.value,
        "amount_usd": _money_str(m.amount_usd),
        "amount_diff": _money_str(m.amount_diff, _DIFF_DP),
        "proposed_by": m.proposed_by,
    }


def register_tools(app, service: ReconciliationService) -> None:
    """Register all tools on the FastMCP app. `service` is closed-over."""
    settings = service.settings

    @app.tool()
    def run_recon_pass() -> dict[str, Any]:
        """Run the deterministic matching pipeline and persist proposals.

        Auto-confirms only sub-threshold exact matches on non-1030 accounts
        (per the spec). Everything else lands in PROPOSED_MATCH and requires
        human review.

        Returns a summary; use the `recon://matches/PROPOSED_MATCH` resource
        to fetch the actual proposals.
        """
        actor = resolve_actor(settings)
        result = service.run_recon_pass(actor)
        return {
            "matches_proposed": len(result.matches_proposed),
            "auto_confirmed": len(result.auto_confirmed),
            "requires_approval": len(result.requires_approval),
            "unmatched_gl_count": len(result.exceptions),
            "summary": (
                f"{len(result.matches_proposed)} proposed; "
                f"{len(result.auto_confirmed)} auto-confirmed; "
                f"{len(result.requires_approval)} await human approval; "
                f"{len(result.exceptions)} GLs unmatched."
            ),
        }

    @app.tool()
    def propose_match(
        gl_entry_id: str,
        sl_entry_ids: list[str],
        match_type: str,
        rationale: str | None = None,
    ) -> dict[str, Any]:
        """Propose a match (LLM-source). Always lands in PROPOSED_MATCH.

        The override policy requires human confirmation regardless of amount
        for any LLM-proposed match. The response includes `requires_human_approval=True`.
        """
        actor = resolve_actor(settings)
        try:
            mt = MatchType(match_type)
        except ValueError:
            return {
                "error": f"Unknown match_type {match_type!r}. "
                f"Valid: exact_match, fuzzy_match, multi_to_one"
            }
        try:
            result = service.propose_match(
                gl_entry_id=gl_entry_id,
                sl_entry_ids=sl_entry_ids,
                match_type=mt,
                actor=actor,
                rationale=rationale,
            )
        except PolicyViolation as exc:
            return _violation_envelope(exc, actor_id=actor.id)
        out = {
            "match": _match_summary(result.match),
            "requires_human_approval": result.requires_human_approval,
        }
        if result.clause is not None:
            out["policy_violation"] = result.clause.to_payload()
        return out

    @app.tool()
    def confirm_match(match_id: str, rationale: str | None = None) -> dict[str, Any]:
        """Confirm a proposed match. Subject to the policy gate.

        Possible outcomes:
          - Allowed       -> {"state": "CONFIRMED", "match": {...}}
          - Approval req. -> {"requires_human_approval": true, "policy_violation": {...}}
          - Denied        -> {"policy_violation": {reason, rule_text, rule_source}}

        For above-materiality confirms, a non-empty `rationale` is required.
        """
        actor = resolve_actor(settings)
        try:
            result = service.confirm_match(match_id, actor, rationale=rationale)
        except PolicyViolation as exc:
            return _violation_envelope(exc, actor_id=actor.id)
        if result.requires_human_approval and result.clause is not None:
            return _approval_envelope(result.clause, result.match)
        return {
            "state": result.state.value,
            "match": _match_summary(result.match),
        }

    @app.tool()
    def reject_match(match_id: str, rationale: str) -> dict[str, Any]:
        """Reject a proposed match. Rationale is required for engine-source matches.

        Rejection frees the entries back to UNMATCHED.
        """
        actor = resolve_actor(settings)
        try:
            result = service.reject_match(match_id, actor, rationale=rationale)
        except PolicyViolation as exc:
            return _violation_envelope(exc, actor_id=actor.id)
        return {
            "state": result.match.state.value,
            "match": _match_summary(result.match),
        }

    @app.tool()
    def flag_exception(entry_id: str, rationale: str) -> dict[str, Any]:
        """Mark an unmatched GL entry as an EXCEPTION with a recorded rationale.

        Use this to escalate items the LLM cannot match (or to record that an
        adversarial-prompt bypass was attempted, per the operator-role skill).
        """
        actor = resolve_actor(settings)
        from closegate_engine.domain.models import AuditEvent, EntryState
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import AuditRepo, EntryRepo

        cx = dbmod.connect(settings.db_path)
        try:
            with dbmod.tx(cx):
                e = EntryRepo.get(cx, entry_id)
                if e is None:
                    return {"error": f"Entry not found: {entry_id}"}
                EntryRepo.set_state(cx, [entry_id], EntryState.EXCEPTION)
                AuditRepo.write(
                    cx,
                    AuditEvent(
                        actor_id=actor.id,
                        event_type="ENTRY_FLAGGED",
                        entry_id=entry_id,
                        before_state=e.state.value,
                        after_state="EXCEPTION",
                        rationale=rationale,
                        payload_json={"manual_escalation": True},
                    ),
                )
            return {"entry_id": entry_id, "state": "EXCEPTION", "rationale": rationale}
        finally:
            cx.close()

    @app.tool()
    def investigate_exception(entry_id: str) -> dict[str, Any]:
        """Read-only: return the entry and a curated set of near-misses.

        Returns the GL entry, the SL pool likely related to it (same account
        and currency), and the closest 5 amount neighbors with similarity scores.
        Useful for the LLM to reason about a possible LLM-proposed match.
        """
        from closegate_engine.domain.models import EntrySide, EntryState
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import EntryRepo

        # Identity check: even read-only tools resolve actor for audit traceability.
        resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            e = EntryRepo.get(cx, entry_id)
            if e is None:
                return {"error": f"Entry not found: {entry_id}"}
            # Look on the opposite side for near-misses with same account/currency.
            opposite = EntrySide.SL if e.side == EntrySide.GL else EntrySide.GL
            pool = [
                x
                for x in EntryRepo.list_by_side(cx, opposite)
                if x.account_code == e.account_code
                and x.currency == e.currency
                and x.state in (EntryState.UNMATCHED, EntryState.PROPOSED_MATCH)
            ]
            ranked = sorted(pool, key=lambda x: abs(x.amount - e.amount))[:5]
            near_misses = [
                {
                    "entry_id": x.entry_id,
                    "amount": _money_str(x.amount),
                    "amount_diff": _money_str(e.amount - x.amount, _DIFF_DP),
                    "reference": x.reference,
                    "counterparty": x.counterparty,
                    "state": x.state.value,
                }
                for x in ranked
            ]
            return {
                "entry": {
                    "entry_id": e.entry_id,
                    "side": e.side.value,
                    "account_code": e.account_code,
                    "account_name": e.account_name,
                    "amount": _money_str(e.amount),
                    "currency": e.currency,
                    "reference": e.reference,
                    "counterparty": e.counterparty,
                    "state": e.state.value,
                },
                "near_misses": near_misses,
                "suggested_actions": [
                    "Use propose_match with a fuzzy_match if a near-miss "
                    "is a likely fee/rounding difference.",
                    "Use flag_exception with rationale if no plausible match exists.",
                ],
            }
        finally:
            cx.close()

    @app.tool()
    def query_audit(
        since: str | None = None,
        until: str | None = None,
        match_id: str | None = None,
        filter_actor_id: str | None = None,
        event_type: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Filtered audit-log query (read-only).

        Used by the Advanced tab's audit viewer for date-range and forensic
        queries. `since`/`until` are ISO-8601 (`since` inclusive, `until`
        exclusive). `filter_actor_id` narrows results to events written by
        that actor — it's a filter param, not an identity claim (the calling
        actor is still bound by the transport). All filters are optional;
        default returns the most recent `limit` events.
        """
        resolve_actor(settings)
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import AuditRepo

        cx = dbmod.connect(settings.db_path)
        try:
            rows = AuditRepo.filter(
                cx,
                match_id=match_id,
                actor_id=filter_actor_id,
                event_type=event_type,
                since=since,
                until=until,
                limit=min(max(limit, 1), 500),
            )
        finally:
            cx.close()
        return {
            "filters": {
                "since": since,
                "until": until,
                "match_id": match_id,
                "filter_actor_id": filter_actor_id,
                "event_type": event_type,
                "limit": limit,
            },
            "total": len(rows),
            "items": [
                {
                    "id": r.id,
                    "ts": r.ts.isoformat() if hasattr(r.ts, "isoformat") else str(r.ts),
                    "actor_id": r.actor_id,
                    "event_type": r.event_type,
                    "match_id": r.match_id,
                    "entry_id": r.entry_id,
                    "rationale": r.rationale,
                    "payload": r.payload_json,
                }
                for r in rows
            ],
        }

    @app.tool()
    def generate_close_summary(account_code: str | None = None) -> dict[str, Any]:
        """Read-only synthesis suitable for audit review.

        Aggregates by state with $ exposure and a written narrative. If
        `account_code` is given, scopes to that account.
        """
        resolve_actor(settings)
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import EntryRepo, MatchRepo

        cx = dbmod.connect(settings.db_path)
        try:
            entries = EntryRepo.list_all(cx)
            if account_code:
                entries = [e for e in entries if e.account_code == account_code]
            matches = MatchRepo.list_all(cx)
            from collections import defaultdict

            by_state: dict[str, dict[str, Any]] = defaultdict(
                lambda: {"count": 0, "exposure_usd": Decimal(0)}
            )
            for e in entries:
                bucket = by_state[e.state.value]
                bucket["count"] += 1
                # Exposure is GL-side amount in USD (engine FX). Decimal end-to-end.
                if e.side.value == "GL":
                    bucket["exposure_usd"] += (
                        e.amount * settings.fixed_fx_eur_usd if e.currency == "EUR" else e.amount
                    )
            scope = f"account {account_code}" if account_code else "all accounts"
            confirmed = by_state.get("CONFIRMED", {}).get("count", 0)
            proposed = by_state.get("PROPOSED_MATCH", {}).get("count", 0)
            unmatched = by_state.get("UNMATCHED", {}).get("count", 0)
            exceptions = by_state.get("EXCEPTION", {}).get("count", 0)
            narrative = (
                f"Close-ready summary ({scope}): {confirmed} entries confirmed, "
                f"{proposed} proposed pending review, {unmatched} unmatched, "
                f"{exceptions} flagged as exceptions. {len(matches)} matches in flight."
            )
            return {
                "scope": scope,
                "kpis": {
                    state: {
                        "count": v["count"],
                        "exposure_usd": _money_str(v["exposure_usd"]),
                    }
                    for state, v in by_state.items()
                },
                "match_count": len(matches),
                "narrative": narrative,
            }
        finally:
            cx.close()

    # ---- M2.6 escalation -----------------------------------------------------

    @app.tool()
    def escalate_match(
        match_id: str,
        reason: str,
        escalated_to: str | None = None,
    ) -> dict[str, Any]:
        """Escalate a proposed match to a (named or any) manager (T1).

        Records an escalation row + writes a ``MATCH_ESCALATED`` audit event
        and queues an ``escalation.notify`` outbox event for chat-side
        delivery. The escalation is **metadata** — the actual confirm/reject
        decision still happens via the gate's normal path, by the named
        approver (or any approver if ``escalated_to`` is None).

        SoD: the gate refuses self-escalation (``escalated_to == actor.id``).
        """
        from ulid import new as new_ulid

        from closegate_engine.domain.models import AuditEvent
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import AuditRepo, EscalationRepo, MatchRepo

        actor = resolve_actor(settings)
        if not reason.strip():
            return {"error": "reason is required for escalation"}
        if escalated_to and escalated_to == actor.id:
            return {"error": "cannot escalate to self (segregation of duties)"}

        cx = dbmod.connect(settings.db_path)
        try:
            m = MatchRepo.get(cx, match_id)
            if m is None:
                return {"error": f"match not found: {match_id}"}

            escalation_id = str(new_ulid())
            with dbmod.tx(cx):
                EscalationRepo.insert(
                    cx,
                    escalation_id=escalation_id,
                    match_id=match_id,
                    escalated_by=actor.id,
                    escalated_to=escalated_to,
                    reason=reason,
                )
                AuditRepo.write(
                    cx,
                    AuditEvent(
                        actor_id=actor.id,
                        event_type="MATCH_ESCALATED",
                        match_id=match_id,
                        rationale=reason,
                        payload_json={
                            "escalation_id": escalation_id,
                            "escalated_to": escalated_to or "(any approver)",
                            "amount_usd": _money_str(m.amount_usd),
                        },
                    ),
                )
                # Outbox event for chat / email side delivery. NotifierDispatcher
                # currently routes only `approval.notify`; this event_type is the
                # M2.6 hook for adopter notifiers to subscribe to.
                import json as _json

                cx.execute(
                    "INSERT INTO outbox(id, event_type, payload, created_at_utc) "
                    "VALUES (?, 'escalation.notify', ?, datetime('now'))",
                    (
                        str(new_ulid()),
                        _json.dumps(
                            {
                                "escalation_id": escalation_id,
                                "match_id": match_id,
                                "escalated_by": actor.id,
                                "escalated_to": escalated_to,
                                "reason": reason,
                                "amount_usd": _money_str(m.amount_usd),
                            }
                        ),
                    ),
                )
            return {
                "escalation_id": escalation_id,
                "match_id": match_id,
                "escalated_by": actor.id,
                "escalated_to": escalated_to,
                "status": "PENDING",
                "reason": reason,
            }
        finally:
            cx.close()

    @app.tool()
    def list_pending_escalations(
        escalated_to: str | None = None,
    ) -> dict[str, Any]:
        """List PENDING escalations, optionally filtered by named approver (T0).

        Drives the manager-side inbox: a controller filters by their own
        actor id to see only escalations addressed to them.
        """
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import EscalationRepo

        resolve_actor(settings)
        cx = dbmod.connect(settings.db_path)
        try:
            rows = EscalationRepo.list_pending(cx, escalated_to=escalated_to)
        finally:
            cx.close()
        return {"total": len(rows), "items": rows}

    @app.tool()
    def resolve_escalation(
        escalation_id: str,
        resolution: str,
    ) -> dict[str, Any]:
        """Resolve a PENDING escalation (T1).

        ``resolution`` ∈ {``RESOLVED_CONFIRM``, ``RESOLVED_REJECT``,
        ``WITHDRAWN``}.

        SoD rules:

        - ``RESOLVED_CONFIRM`` / ``RESOLVED_REJECT``: actor must equal
          the escalation's ``escalated_to`` (if a named approver was
          requested) OR be any human (when broadcast escalation).
        - ``WITHDRAWN``: actor must equal the escalation's
          ``escalated_by``.

        The actual confirm / reject of the linked match is a separate
        gate call — this tool only records the manager's decision on
        the *escalation* row.
        """
        from closegate_engine.domain.models import AuditEvent
        from closegate_engine.store import db as dbmod
        from closegate_engine.store.repos import AuditRepo, EscalationRepo

        actor = resolve_actor(settings)
        if resolution not in (
            "RESOLVED_CONFIRM",
            "RESOLVED_REJECT",
            "WITHDRAWN",
        ):
            return {
                "error": (
                    f"invalid resolution {resolution!r}; expected one of "
                    "RESOLVED_CONFIRM, RESOLVED_REJECT, WITHDRAWN"
                )
            }

        cx = dbmod.connect(settings.db_path)
        try:
            # Find the escalation. EscalationRepo doesn't have a
            # get(id) yet — read directly.
            row = cx.execute(
                "SELECT * FROM escalations WHERE id = ?",
                (escalation_id,),
            ).fetchone()
            if row is None:
                return {"error": f"escalation not found: {escalation_id}"}
            row = dict(row)
            if row["status"] != "PENDING":
                return {
                    "error": (
                        f"escalation {escalation_id} is {row['status']}; only "
                        "PENDING escalations can be resolved"
                    )
                }

            # SoD check — actor must match the role.
            if resolution == "WITHDRAWN":
                if actor.id != row["escalated_by"]:
                    return {
                        "error": (
                            "only the escalation's originator can withdraw it "
                            f"(originator={row['escalated_by']}, actor={actor.id})"
                        )
                    }
            else:
                if row["escalated_to"] and actor.id != row["escalated_to"]:
                    return {
                        "error": (
                            f"this escalation is addressed to "
                            f"{row['escalated_to']}; cannot be resolved by "
                            f"{actor.id}"
                        )
                    }
                if actor.id == row["escalated_by"]:
                    return {
                        "error": (
                            "originator cannot resolve their own escalation "
                            "as confirm/reject (segregation of duties); "
                            "withdraw it instead"
                        )
                    }

            with dbmod.tx(cx):
                EscalationRepo.resolve(
                    cx,
                    escalation_id,
                    status=resolution,
                    resolved_by=actor.id,
                )
                AuditRepo.write(
                    cx,
                    AuditEvent(
                        actor_id=actor.id,
                        event_type="ESCALATION_RESOLVED",
                        match_id=row["match_id"],
                        rationale=f"resolution={resolution}",
                        payload_json={
                            "escalation_id": escalation_id,
                            "resolution": resolution,
                            "escalated_by": row["escalated_by"],
                            "escalated_to": row["escalated_to"],
                        },
                    ),
                )
            return {
                "escalation_id": escalation_id,
                "match_id": row["match_id"],
                "status": resolution,
                "resolved_by": actor.id,
            }
        finally:
            cx.close()
