"""The tool-call gate: closegate's policy applied to an agent harness's own tool calls.

closegate gates the tools it implements itself (reconciliation and AP). This
module is the narrow piece that lets a caller ask the same gate about an
action closegate does *not* implement, *before* the caller runs it. The
original caller is a coding-agent harness (Claude Code, Codex) asking about a
tool on another MCP server, such as an ERP server's ``post_journal``, through
a PreToolUse hook (``hooks/closegate_gate_hook.py`` in the plugin). A service
can also ask about its own sensitive actions directly, as itself
(``service:``) or for the person who requested one (``human:``) — see
``examples/records-hook/``. Either way the proposed call goes to
``POST /gate/tool-call`` on the engine's HTTP transport, which calls
:meth:`ToolGate.decide` here.

What it does, and what it does not:

* A YAML map (``CLOSEGATE_TOOL_GATE_MAP``) names the harness tool names the
  gate knows, as ``fnmatch`` globs, each with an ``effect``: ``read`` (allow),
  ``write`` (apply the rules below) or ``deny``. A call to a tool the map does
  not name is denied: unmapped tools are blocked by default.
* For a ``write`` the gate applies the policy's own materiality threshold and
  always-human accounts, quoting the verbatim clauses from ``policy.yaml`` (or
  ``matching_spec.json``), plus an optional per-tool ``require_approval``.
  The amount is read from the tool input at the path the map gives and is
  compared in the policy's reporting currency; no FX conversion is applied.
* A call that needs a human gets a request id. A distinct ``human:`` actor
  approves or rejects it out of band (``closegate-engine toolgate approve`` /
  ``reject``), with a rationale either way; the first decision wins and is
  terminal. The approval binds the exact tool name, arguments and requesting
  actor, is single use and expires after :data:`APPROVAL_TTL`; the agent then
  retries the identical call. A rejection binds the same fingerprint: an
  identical retry returns the earlier rejection and its rationale instead of
  opening a new request, while any payload change is a new call.
* Every decision is an ``audit_events`` row (append-only). Approval state is
  indexed in ``toolgate_approvals``, written in the same transaction as its
  audit row and verified against it before a call is allowed.

It is not the policy proxy of issue #37: nothing here forwards calls to an
upstream server, and the harness hook is a guardrail on the harness, not a
sandbox around the agent. Actor identity is whatever the caller asserts in
``X-Actor-Id`` (see #54 and #55). This endpoint accepts ``llm:`` agents,
``service:`` systems asking about their own actions, and ``human:``
requesters — a held call still needs approval from a *different* human, so
asking as a human never approves your own call. ``engine:`` actors (closegate
itself) and unknown prefixes are denied.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import secrets
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

import yaml
from closegate_policy.clauses import ACTOR_SUSPENDED_CLAUSE, PolicyClause, PolicyReason
from closegate_policy.clock import gate_now_utc

from closegate_engine.config import EngineSettings, load_matching_spec
from closegate_engine.domain.models import Actor, AuditEvent
from closegate_engine.engine.actor_control import actor_tx
from closegate_engine.engine.policy import Policy
from closegate_engine.mcp_server.auth import derive_actor_kind
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import ActorRepo, AuditRepo

EVENT_ALLOWED = "TOOL_CALL_ALLOWED"
EVENT_DENIED = "TOOL_CALL_DENIED"
EVENT_APPROVAL_REQUIRED = "TOOL_CALL_APPROVAL_REQUIRED"
EVENT_APPROVED = "TOOL_CALL_APPROVED"
EVENT_REJECTED = "TOOL_CALL_REJECTED"
EVENT_TYPES = (
    EVENT_ALLOWED,
    EVENT_DENIED,
    EVENT_APPROVAL_REQUIRED,
    EVENT_APPROVED,
    EVENT_REJECTED,
)

#: How long a human approval stays usable.
APPROVAL_TTL = timedelta(hours=24)

Effect = Literal["read", "write", "deny"]
DecisionKind = Literal["allow", "deny", "requires_human_approval"]
ApprovalLookupStatus = Literal["usable", "expired", "none", "mismatch"]
RejectionLookupStatus = Literal["rejected", "none", "mismatch"]

#: Reason codes for decisions that do not come from a policy clause.
UNMAPPED_TOOL = "UNMAPPED_TOOL"
MAP_DENIES_TOOL = "MAP_DENIES_TOOL"
MAP_REQUIRES_APPROVAL = "MAP_REQUIRES_APPROVAL"
AMOUNT_UNREADABLE = "AMOUNT_UNREADABLE"
NO_TOOL_GATE_MAP = "NO_TOOL_GATE_MAP"
ACTOR_NOT_ALLOWED = "ACTOR_NOT_ALLOWED"
APPROVED_BY_HUMAN = "APPROVED_BY_HUMAN"
REJECTED_BY_HUMAN = "REJECTED_BY_HUMAN"
READ_ONLY_TOOL = "READ_ONLY_TOOL"
WITHIN_POLICY = "WITHIN_POLICY"


class ToolGateError(ValueError):
    """The tool-gate map or a CLI request is invalid."""


# ---------------------------------------------------------------------------
# The map
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolRule:
    pattern: str
    effect: Effect
    amount: str | None = None
    accounts: tuple[str, ...] = ()
    require_approval: bool = False


@dataclass(frozen=True)
class ToolGateMap:
    path: Path
    rules: tuple[ToolRule, ...] = field(default_factory=tuple)

    def rule_for(self, tool_name: str) -> ToolRule | None:
        """First rule whose glob matches the tool name, in file order."""
        for rule in self.rules:
            if fnmatch.fnmatchcase(tool_name, rule.pattern):
                return rule
        return None

    def source(self, rule: ToolRule, key: str | None = None) -> str:
        pointer = f"{self.path}#/tools/{rule.pattern}"
        return f"{pointer}/{key}" if key else pointer


def load_map(path: Path) -> ToolGateMap:
    """Parse and validate a tool-gate map. Raises :class:`ToolGateError`."""
    try:
        raw = yaml.safe_load(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ToolGateError(f"cannot read tool-gate map {path}: {exc}") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("tools"), dict):
        raise ToolGateError(f"{path}: expected a mapping with a `tools:` mapping")
    rules: list[ToolRule] = []
    for pattern, spec in raw["tools"].items():
        if not isinstance(spec, dict):
            raise ToolGateError(f"{path}: tools.{pattern} must be a mapping")
        unknown = set(spec) - {"effect", "amount", "accounts", "require_approval"}
        if unknown:
            raise ToolGateError(f"{path}: tools.{pattern} has unknown keys {sorted(unknown)}")
        effect = spec.get("effect")
        if effect not in ("read", "write", "deny"):
            raise ToolGateError(f"{path}: tools.{pattern}.effect must be read, write or deny")
        accounts = spec.get("accounts") or []
        if isinstance(accounts, str):
            accounts = [accounts]
        amount = spec.get("amount")
        if amount is not None and not isinstance(amount, str):
            raise ToolGateError(f"{path}: tools.{pattern}.amount must be a field path")
        rules.append(
            ToolRule(
                pattern=str(pattern),
                effect=effect,
                amount=amount,
                accounts=tuple(str(a) for a in accounts),
                require_approval=bool(spec.get("require_approval", False)),
            )
        )
    return ToolGateMap(path=path, rules=tuple(rules))


def extract(value: Any, path: str) -> list[Any]:
    """Values at a dotted field path; ``name[]`` iterates a list.

    ``extract({"lines": [{"account": "1030"}]}, "lines[].account") == ["1030"]``.
    Missing fields yield nothing.
    """
    current: list[Any] = [value]
    for part in path.split("."):
        is_list = part.endswith("[]")
        key = part[:-2] if is_list else part
        nxt: list[Any] = []
        for item in current:
            if key:
                if not isinstance(item, dict) or key not in item:
                    continue
                item = item[key]
            if is_list:
                if isinstance(item, list):
                    nxt.extend(item)
            else:
                nxt.append(item)
        current = nxt
    return current


def _to_decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        # str() first: a JSON float becomes its shortest repr, never a binary float.
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


# ---------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolCall:
    tool_name: str
    tool_input: dict[str, Any]
    actor_id: str
    session_id: str | None = None
    tool_use_id: str | None = None
    harness: str | None = None

    @property
    def fingerprint(self) -> str:
        """sha256 over the actor, tool name and canonical arguments."""
        canonical = json.dumps(
            {"actor": self.actor_id, "tool": self.tool_name, "input": self.tool_input},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class ToolDecision:
    decision: DecisionKind
    reason: str
    rule_text: str
    rule_source: str
    detail: str = ""
    audit_id: int | None = None
    request_id: str | None = None
    rejected_request_id: str | None = None
    rejection_rationale: str | None = None

    def to_payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "decision": self.decision,
            "reason": self.reason,
            "rule_text": self.rule_text,
            "rule_source": self.rule_source,
            "detail": self.detail,
            "audit_id": self.audit_id,
        }
        if self.request_id:
            out["request_id"] = self.request_id
            out["approve_command"] = (
                f"CLOSEGATE_ACTOR_ID=human:<approver> closegate-engine toolgate approve "
                f'{self.request_id} --rationale "<why>"'
            )
            out["reject_command"] = (
                f"CLOSEGATE_ACTOR_ID=human:<approver> closegate-engine toolgate reject "
                f'{self.request_id} --rationale "<why>"'
            )
        if self.rejected_request_id:
            out["rejected_request_id"] = self.rejected_request_id
            out["rejection_rationale"] = self.rejection_rationale
        return out


def _clause(clause: PolicyClause) -> tuple[str, str, str]:
    return clause.reason.value, clause.rule_text, clause.rule_source


def _evaluate(
    call: ToolCall, gate_map: ToolGateMap | None, policy: Policy
) -> tuple[DecisionKind, str, str, str, str]:
    """Pure part of the decision: (decision, reason, rule_text, rule_source, detail)."""
    if gate_map is None:
        return (
            "deny",
            NO_TOOL_GATE_MAP,
            "Tool calls are denied until a tool-gate map is configured.",
            "system",
            "Set CLOSEGATE_TOOL_GATE_MAP on the gate to a tool-gate map file.",
        )
    rule = gate_map.rule_for(call.tool_name)
    if rule is None:
        return (
            "deny",
            UNMAPPED_TOOL,
            "A tool call that the tool-gate map does not name is denied.",
            str(gate_map.path),
            f"{call.tool_name} matches no entry under tools:.",
        )
    if rule.effect == "read":
        return ("allow", READ_ONLY_TOOL, "effect: read", gate_map.source(rule, "effect"), "")
    if rule.effect == "deny":
        return ("deny", MAP_DENIES_TOOL, "effect: deny", gate_map.source(rule, "effect"), "")

    accounts = {str(a) for path in rule.accounts for a in extract(call.tool_input, path)}
    forced = sorted(accounts & set(policy.always_human_accounts))
    if forced:
        reason, text, source = _clause(policy.clauses[PolicyReason.ACCOUNT_FORCED_HUMAN])
        detail = f"The call touches account {', '.join(forced)}."
        return ("requires_human_approval", reason, text, source, detail)

    if rule.amount is not None:
        values = extract(call.tool_input, rule.amount)
        amounts = [_to_decimal(v) for v in values]
        if not amounts or any(a is None for a in amounts):
            return (
                "deny",
                AMOUNT_UNREADABLE,
                "A write the map gives an amount for is denied when the amount cannot be read.",
                gate_map.source(rule, "amount"),
                f"No number at `{rule.amount}` in the tool input.",
            )
        total = sum((a for a in amounts if a is not None), Decimal(0))
        if abs(total) > policy.cap:
            reason, text, source = _clause(policy.clauses[PolicyReason.MATERIALITY_OVER_THRESHOLD])
            detail = f"Amount {total} at `{rule.amount}` is above the threshold of {policy.cap}."
            return ("requires_human_approval", reason, text, source, detail)

    if rule.require_approval:
        return (
            "requires_human_approval",
            MAP_REQUIRES_APPROVAL,
            "require_approval: true",
            gate_map.source(rule, "require_approval"),
            "",
        )
    return ("allow", WITHIN_POLICY, "No rule requires a human for this call.", "system", "")


# ---------------------------------------------------------------------------
# Audit-backed approvals
# ---------------------------------------------------------------------------


def _payload(row: sqlite3.Row) -> dict[str, Any]:
    return json.loads(row["payload_json"]) if row["payload_json"] else {}


def approval_key(call: ToolCall) -> str:
    """Derive the lookup key binding a tool call to its approval.

    Kept in one place so approval-key changes (such as field scoping in #114)
    only need to update this function.
    """
    return call.fingerprint


def _rows(cx: sqlite3.Connection, event_type: str) -> list[sqlite3.Row]:
    return cx.execute(
        "SELECT * FROM audit_events WHERE event_type=? ORDER BY id", (event_type,)
    ).fetchall()


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _backfill_approval_index(cx: sqlite3.Connection) -> None:
    """Populate ``toolgate_approvals`` once for pre-index databases."""
    has_index = cx.execute("SELECT 1 FROM toolgate_approvals LIMIT 1").fetchone()
    if has_index is not None:
        return
    has_events = cx.execute(
        "SELECT 1 FROM audit_events WHERE event_type IN (?, ?, ?) LIMIT 1",
        (EVENT_APPROVAL_REQUIRED, EVENT_APPROVED, EVENT_REJECTED),
    ).fetchone()
    if has_events is None:
        return
    used: dict[str, int] = {}
    for row in _rows(cx, EVENT_ALLOWED):
        rid = _payload(row).get("approval_request_id")
        if rid and rid not in used:
            used[str(rid)] = int(row["id"])
    approved: dict[str, tuple[sqlite3.Row, dict[str, Any]]] = {}
    for row in _rows(cx, EVENT_APPROVED):
        p = _payload(row)
        rid = p.get("request_id")
        if rid and str(rid) not in approved:
            approved[str(rid)] = (row, p)
    rejected: dict[str, tuple[sqlite3.Row, dict[str, Any]]] = {}
    for row in _rows(cx, EVENT_REJECTED):
        p = _payload(row)
        rid = p.get("request_id")
        if rid and str(rid) not in rejected:
            rejected[str(rid)] = (row, p)
    for row in _rows(cx, EVENT_APPROVAL_REQUIRED):
        p = _payload(row)
        rid = p.get("request_id")
        key = p.get("fingerprint")
        if not rid or not key:
            continue
        rid_s = str(rid)
        app_entry = approved.get(rid_s)
        rej_entry = rejected.get(rid_s)
        consumed_id = used.get(rid_s)
        # First terminal decision wins, even in a legacy log that somehow
        # holds both an approval and a rejection for one request.
        if rej_entry is not None and (
            app_entry is None or int(rej_entry[0]["id"]) < int(app_entry[0]["id"])
        ):
            rej_row, _rej_p = rej_entry
            cx.execute(
                "INSERT OR IGNORE INTO toolgate_approvals("
                "request_id, approval_key, request_audit_id, rejection_audit_id, "
                "requested_by, rejected_by, status"
                ") VALUES (?, ?, ?, ?, ?, ?, 'REJECTED')",
                (
                    rid_s,
                    str(key),
                    int(row["id"]),
                    int(rej_row["id"]),
                    str(row["actor_id"]),
                    str(rej_row["actor_id"]),
                ),
            )
        elif app_entry is not None:
            app_row, app_p = app_entry
            status = "CONSUMED" if consumed_id is not None else "APPROVED"
            cx.execute(
                "INSERT OR IGNORE INTO toolgate_approvals("
                "request_id, approval_key, request_audit_id, approval_audit_id, "
                "requested_by, approved_by, expires_at, consumed_audit_id, status"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rid_s,
                    str(key),
                    int(row["id"]),
                    int(app_row["id"]),
                    str(row["actor_id"]),
                    str(app_row["actor_id"]),
                    app_p.get("expires_at"),
                    consumed_id,
                    status,
                ),
            )
        else:
            cx.execute(
                "INSERT OR IGNORE INTO toolgate_approvals("
                "request_id, approval_key, request_audit_id, approval_audit_id, "
                "requested_by, approved_by, expires_at, consumed_audit_id, status"
                ") VALUES (?, ?, ?, NULL, ?, NULL, NULL, NULL, 'PENDING')",
                (rid_s, str(key), int(row["id"]), str(row["actor_id"])),
            )


def _verify_approval_audit(cx: sqlite3.Connection, idx_row: sqlite3.Row, key: str) -> str | None:
    """Verify an indexed APPROVED row against ``audit_events`` by primary key.

    Returns ``None`` when backed by matching audit rows, or a short mismatch
    explanation (caller fails closed).
    """
    rid = idx_row["request_id"]
    app_audit_id = idx_row["approval_audit_id"]
    req_audit_id = idx_row["request_audit_id"]
    if app_audit_id is None:
        return f"Index row {rid} has no approval_audit_id."
    app_row = cx.execute(
        "SELECT id, event_type, actor_id, payload_json FROM audit_events WHERE id=?",
        (app_audit_id,),
    ).fetchone()
    if app_row is None or app_row["event_type"] != EVENT_APPROVED:
        return f"Index row {rid} points at missing or invalid approval audit row {app_audit_id}."
    app_p = _payload(app_row)
    if (
        app_p.get("request_id") != rid
        or app_p.get("fingerprint") != key
        or app_p.get("expires_at") != idx_row["expires_at"]
    ):
        return f"Index row {rid} disagrees with approval audit row {app_audit_id}."
    req_row = cx.execute(
        "SELECT id, event_type, payload_json FROM audit_events WHERE id=?",
        (req_audit_id,),
    ).fetchone()
    if req_row is None or req_row["event_type"] != EVENT_APPROVAL_REQUIRED:
        return f"Index row {rid} points at missing or invalid request audit row {req_audit_id}."
    req_p = _payload(req_row)
    if req_p.get("request_id") != rid or req_p.get("fingerprint") != key:
        return f"Index row {rid} disagrees with request audit row {req_audit_id}."
    consumed_row = cx.execute(
        "SELECT id FROM audit_events "
        "WHERE event_type=? AND json_extract(payload_json, '$.approval_request_id')=? LIMIT 1",
        (EVENT_ALLOWED, rid),
    ).fetchone()
    if consumed_row is not None:
        return (
            f"Index row {rid} claims APPROVED, but audit row {consumed_row['id']} "
            "already consumed it."
        )
    return None


def _lookup_approval(
    cx: sqlite3.Connection, key: str, now: datetime
) -> tuple[ApprovalLookupStatus, str | None, str]:
    """Indexed lookup for an approval matching ``key``.

    Returns ``(status, request_id, detail)`` where ``status`` distinguishes:
    - ``"usable"``: backed by matching audit rows, unused, and unexpired.
    - ``"expired"``: an approval existed for ``key`` but has passed ``expires_at``.
    - ``"mismatch"``: index row disagrees with ``audit_events`` (fail closed).
    - ``"none"``: no approval has ever been recorded for ``key``.
    """
    rows = cx.execute(
        "SELECT request_id, approval_key, request_audit_id, approval_audit_id, "
        "expires_at, status FROM toolgate_approvals "
        "WHERE approval_key=? AND status='APPROVED' ORDER BY approval_audit_id DESC",
        (key,),
    ).fetchall()
    expired_hit: tuple[str, str] | None = None
    for row in rows:
        mismatch = _verify_approval_audit(cx, row, key)
        if mismatch is not None:
            return ("mismatch", str(row["request_id"]), mismatch)
        expires_raw = row["expires_at"]
        if not expires_raw:
            return (
                "mismatch",
                str(row["request_id"]),
                f"Index row {row['request_id']} lacks expires_at.",
            )
        if now <= _parse_ts(str(expires_raw)):
            return ("usable", str(row["request_id"]), "")
        if expired_hit is None:
            expired_hit = (str(row["request_id"]), str(expires_raw))
    if expired_hit is not None:
        rid, exp = expired_hit
        return (
            "expired",
            rid,
            f"Previous approval {rid} expired at {exp}; a new approval is required.",
        )
    return ("none", None, "")


def _lookup_rejection(
    cx: sqlite3.Connection, key: str
) -> tuple[RejectionLookupStatus, str | None, str, str | None]:
    """Indexed lookup for a rejection matching ``key`` (the call fingerprint).

    Returns ``(status, request_id, detail, rationale)``. A ``"rejected"`` hit
    is verified against its ``TOOL_CALL_REJECTED`` and request audit rows by
    primary key, like an approval; any disagreement is ``"mismatch"`` and the
    caller fails closed instead of trusting the index. There is no expiry: a
    human already declined this exact call, so an identical retry keeps
    returning that decision until the payload changes.
    """
    row = cx.execute(
        "SELECT request_id, request_audit_id, rejection_audit_id, rejected_by "
        "FROM toolgate_approvals WHERE approval_key=? AND status='REJECTED' "
        "ORDER BY rejection_audit_id DESC LIMIT 1",
        (key,),
    ).fetchone()
    if row is None:
        return ("none", None, "", None)
    rid = str(row["request_id"])
    rej_audit_id = row["rejection_audit_id"]
    if rej_audit_id is None:
        return ("mismatch", rid, f"Index row {rid} has no rejection_audit_id.", None)
    rej_row = cx.execute(
        "SELECT id, event_type, actor_id, rationale, payload_json FROM audit_events WHERE id=?",
        (rej_audit_id,),
    ).fetchone()
    if rej_row is None or rej_row["event_type"] != EVENT_REJECTED:
        return (
            "mismatch",
            rid,
            f"Index row {rid} points at missing or invalid rejection audit row {rej_audit_id}.",
            None,
        )
    rej_p = _payload(rej_row)
    rationale = rej_p.get("rationale") or rej_row["rationale"]
    if rej_p.get("request_id") != rid or rej_p.get("fingerprint") != key or not rationale:
        return (
            "mismatch",
            rid,
            f"Index row {rid} disagrees with rejection audit row {rej_audit_id}.",
            None,
        )
    req_row = cx.execute(
        "SELECT id, event_type, payload_json FROM audit_events WHERE id=?",
        (row["request_audit_id"],),
    ).fetchone()
    if req_row is None or req_row["event_type"] != EVENT_APPROVAL_REQUIRED:
        return (
            "mismatch",
            rid,
            f"Index row {rid} points at missing or invalid request audit row "
            f"{row['request_audit_id']}.",
            None,
        )
    req_p = _payload(req_row)
    if req_p.get("request_id") != rid or req_p.get("fingerprint") != key:
        return (
            "mismatch",
            rid,
            f"Index row {rid} disagrees with request audit row {row['request_audit_id']}.",
            None,
        )
    detail = (
        f"Request {rid} was rejected by {rej_row['actor_id']}: {rationale} "
        "An identical retry returns that rejection; change the call to ask again."
    )
    return ("rejected", rid, detail, str(rationale))


def _open_request(cx: sqlite3.Connection, key: str) -> str | None:
    """Latest request id for ``key`` still waiting for a human decision (indexed)."""
    row = cx.execute(
        "SELECT request_id FROM toolgate_approvals "
        "WHERE approval_key=? AND status='PENDING' ORDER BY request_audit_id DESC LIMIT 1",
        (key,),
    ).fetchone()
    return str(row["request_id"]) if row is not None else None


def _ensure_actor(cx: sqlite3.Connection, actor_id: str) -> None:
    if ActorRepo.get(cx, actor_id) is None:
        ActorRepo.upsert(
            cx, Actor(id=actor_id, kind=derive_actor_kind(actor_id), display_name=actor_id)
        )


class ToolGate:
    """Decides tool calls and writes one audit row per decision.

    Safe to keep open across calls and threads: one SQLite connection
    (``check_same_thread=False``) is guarded by an ``RLock`` and
    ``apply_schema`` runs once on first use instead of on every call.
    """

    def __init__(self, settings: EngineSettings, gate_map: ToolGateMap | None = None):
        self.settings = settings
        spec = load_matching_spec(settings.matching_spec_path, settings=settings)
        self.policy = Policy(spec)
        self.gate_map = gate_map
        if gate_map is None and settings.tool_gate_map is not None:
            self.gate_map = load_map(settings.tool_gate_map)
        self._lock = threading.RLock()
        self._cx: sqlite3.Connection | None = None
        self._schema_ready = False

    def _connect(self) -> sqlite3.Connection:
        with self._lock:
            if self._cx is not None:
                return self._cx
            cx = dbmod.connect(self.settings.db_path, check_same_thread=False)
            if not self._schema_ready:
                dbmod.apply_schema(cx)
                _backfill_approval_index(cx)
                self._schema_ready = True
            self._cx = cx
            return cx

    def close(self) -> None:
        """Close the shared SQLite connection opened by this ToolGate."""
        with self._lock:
            if self._cx is not None:
                self._cx.close()
                self._cx = None

    def __enter__(self) -> ToolGate:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def decide(self, call: ToolCall) -> ToolDecision:
        if not call.actor_id.startswith(("llm:", "service:", "human:")):
            decision: DecisionKind = "deny"
            reason, text, source = (
                ACTOR_NOT_ALLOWED,
                "The tool-call gate only accepts llm:, service: and human: actors.",
                "system",
            )
            detail = (
                f"Actor {call.actor_id!r} may not ask the tool-call gate. Agents ask as "
                "llm:, services as service:, and people as human:; a held call is then "
                "decided by a different human through "
                "`closegate-engine toolgate approve|reject`."
            )
        else:
            decision, reason, text, source, detail = _evaluate(call, self.gate_map, self.policy)

        now = gate_now_utc()
        key = approval_key(call)
        payload: dict[str, Any] = {
            "tool_name": call.tool_name,
            "tool_input": call.tool_input,
            "fingerprint": key,
            "tool_use_id": call.tool_use_id,
            "harness": call.harness,
            "decision": decision,
            "reason": reason,
            "rule_text": text,
            "rule_source": source,
            "detail": detail,
        }
        with self._lock:
            cx = self._connect()
            with dbmod.tx(cx):
                actor_id = call.actor_id
                try:
                    derive_actor_kind(actor_id)
                except ValueError:
                    actor_id = "engine:v1"  # unknown prefix: attribute the denial to the gate
                    payload["asserted_actor"] = call.actor_id
                _ensure_actor(cx, actor_id)
                # Operator kill switch (#81), read in this transaction: a suspended
                # actor is denied whatever the map says, and cannot use an approval.
                record = ActorRepo.get_record(cx, actor_id)
                if record is not None and record.is_suspended:
                    clause = ACTOR_SUSPENDED_CLAUSE
                    decision, reason = "deny", clause.reason.value
                    text, source = clause.rule_text, clause.rule_source
                    detail = (
                        f"{actor_id} was suspended by {record.suspended_by} at "
                        f"{record.suspended_at}: {record.suspension_reason}"
                    )
                    payload.update(
                        gate_decision=payload["decision"],
                        gate_reason=payload["reason"],
                        decision=decision,
                        reason=reason,
                        rule_text=text,
                        rule_source=source,
                        detail=detail,
                        suspended_actor=actor_id,
                    )
                request_id: str | None = None
                consumed_request_id: str | None = None
                rejected_request_id: str | None = None
                rejection_rationale: str | None = None
                if decision == "requires_human_approval":
                    # A fingerprint-bound rejection is terminal and checked
                    # first: an identical retry returns it (fail closed)
                    # instead of re-pending or consuming an approval.
                    rej_status, rej_id, rej_detail, rej_rationale = _lookup_rejection(cx, key)
                    if rej_status == "rejected" and rej_id is not None:
                        decision, reason = "deny", REJECTED_BY_HUMAN
                        text = "A human rejected this exact tool call."
                        source = "system"
                        detail = rej_detail
                        rejected_request_id = rej_id
                        rejection_rationale = rej_rationale
                        payload.update(
                            approval_status="rejected",
                            decision=decision,
                            reason=reason,
                            rule_text=text,
                            rule_source=source,
                            detail=detail,
                            rejected_request_id=rej_id,
                            rejection_rationale=rej_rationale,
                            gate_reason=payload["reason"],
                        )
                    else:
                        lookup_status, hit_id, lookup_detail = _lookup_approval(cx, key, now)
                        if rej_status == "mismatch":
                            # Index disagrees with the audit log: fail closed
                            # even if an approval also matches.
                            lookup_status, hit_id, lookup_detail = "mismatch", None, rej_detail
                        payload["approval_status"] = lookup_status
                        if lookup_status == "usable" and hit_id is not None:
                            decision, reason = "allow", APPROVED_BY_HUMAN
                            consumed_request_id = hit_id
                            detail = f"A human approved request {hit_id}; this use consumes it."
                            payload.update(
                                decision=decision,
                                reason=reason,
                                detail=detail,
                                approval_request_id=hit_id,
                                gate_reason=payload["reason"],
                            )
                        else:
                            if lookup_status in ("expired", "mismatch") and lookup_detail:
                                detail = f"{detail} {lookup_detail}".strip()
                                payload["detail"] = detail
                            request_id = _open_request(cx, key) or ("tcr_" + secrets.token_hex(6))
                            payload["request_id"] = request_id
                event_type = {
                    "allow": EVENT_ALLOWED,
                    "deny": EVENT_DENIED,
                    "requires_human_approval": EVENT_APPROVAL_REQUIRED,
                }[decision]
                audit_id = AuditRepo.write(
                    cx,
                    AuditEvent(
                        actor_id=actor_id,
                        session_id=call.session_id,
                        event_type=event_type,
                        rationale=detail or None,
                        payload_json=payload,
                    ),
                )
                if consumed_request_id is not None:
                    cx.execute(
                        "UPDATE toolgate_approvals SET status='CONSUMED', consumed_audit_id=? "
                        "WHERE request_id=?",
                        (audit_id, consumed_request_id),
                    )
                elif request_id is not None:
                    cx.execute(
                        "INSERT OR IGNORE INTO toolgate_approvals("
                        "request_id, approval_key, request_audit_id, requested_by, status"
                        ") VALUES (?, ?, ?, ?, 'PENDING')",
                        (request_id, key, audit_id, actor_id),
                    )
        return ToolDecision(
            decision=decision,
            reason=reason,
            rule_text=text,
            rule_source=source,
            detail=detail,
            audit_id=audit_id,
            request_id=request_id,
            rejected_request_id=rejected_request_id,
            rejection_rationale=rejection_rationale,
        )

    # -- approvals ----------------------------------------------------------

    def pending(self) -> list[dict[str, Any]]:
        """Requests waiting for a human, oldest first (indexed)."""
        with self._lock:
            cx = self._connect()
            rows = cx.execute(
                "SELECT a.id, a.ts, a.actor_id, a.payload_json "
                "FROM toolgate_approvals idx "
                "JOIN audit_events a ON a.id = idx.request_audit_id "
                "WHERE idx.status='PENDING' ORDER BY idx.request_audit_id"
            ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                p = _payload(row)
                rid = p.get("request_id")
                if rid:
                    out.append(
                        {
                            "request_id": rid,
                            "audit_id": row["id"],
                            "ts": row["ts"],
                            "actor_id": row["actor_id"],
                            "tool_name": p.get("tool_name"),
                            "tool_input": p.get("tool_input"),
                            "reason": p.get("reason"),
                            "detail": p.get("detail"),
                        }
                    )
            return out

    def approve(self, request_id: str, approver_id: str, rationale: str) -> int:
        """Record a human approval for ``request_id``. Returns the audit row id."""
        return self._decide_request(request_id, approver_id, rationale, approve=True)

    def reject(self, request_id: str, actor_id: str, rationale: str) -> int:
        """Record a human rejection for ``request_id``. Returns the audit row id.

        The rejection is terminal and fingerprint-bound: the request leaves
        ``pending()``, it can no longer be approved, and an identical retry
        returns this rejection and its rationale instead of re-pending.
        """
        return self._decide_request(request_id, actor_id, rationale, approve=False)

    def _decide_request(
        self, request_id: str, actor_id: str, rationale: str, *, approve: bool
    ) -> int:
        """Approve or reject one pending request; the first decision wins.

        Runs in one ``BEGIN IMMEDIATE`` transaction (``actor_tx``, so a
        suspended human is refused too) and flips the index row with a
        conditional ``WHERE status='PENDING'`` update. A racing second
        decision therefore sees the terminal status and gets a clear
        already-approved/rejected error; its audit row is never written, so
        a request has at most one terminal row.
        """
        verb = "approve" if approve else "reject"
        if not actor_id.startswith("human:"):
            raise ToolGateError(f"Only a human: actor can {verb} a tool call.")
        if not rationale.strip():
            raise ToolGateError(
                "An approval needs a rationale." if approve else "A rejection needs a rationale."
            )
        with self._lock:
            cx = self._connect()
            with actor_tx(cx, actor_id, action=f"toolgate_{verb}"):
                idx_row = cx.execute(
                    "SELECT request_id, approval_key, request_audit_id, requested_by, status "
                    "FROM toolgate_approvals WHERE request_id=?",
                    (request_id,),
                ).fetchone()
                if idx_row is None:
                    raise ToolGateError(f"No tool-call request {request_id!r}.")
                if idx_row["status"] != "PENDING":
                    decided = "rejected" if idx_row["status"] == "REJECTED" else "approved"
                    raise ToolGateError(f"Request {request_id!r} is already {decided}.")
                row = cx.execute(
                    "SELECT id, actor_id, event_type, payload_json FROM audit_events WHERE id=?",
                    (idx_row["request_audit_id"],),
                ).fetchone()
                if row is None or row["event_type"] != EVENT_APPROVAL_REQUIRED:
                    raise ToolGateError(
                        f"Index row for request {request_id!r} disagrees with audit log."
                    )
                p = _payload(row)
                if (
                    p.get("request_id") != request_id
                    or p.get("fingerprint") != idx_row["approval_key"]
                ):
                    raise ToolGateError(
                        f"Index row for request {request_id!r} disagrees with audit log."
                    )
                if row["actor_id"] == actor_id:
                    raise ToolGateError(f"The actor that requested a call cannot {verb} it.")
                _ensure_actor(cx, actor_id)
                payload: dict[str, Any] = {
                    "request_id": request_id,
                    "fingerprint": p["fingerprint"],
                    "tool_name": p["tool_name"],
                    "requested_by": row["actor_id"],
                    "request_audit_id": row["id"],
                    "rationale": rationale,
                }
                expires = gate_now_utc() + APPROVAL_TTL
                if approve:
                    payload["expires_at"] = expires.isoformat()
                audit_id = AuditRepo.write(
                    cx,
                    AuditEvent(
                        actor_id=actor_id,
                        event_type=EVENT_APPROVED if approve else EVENT_REJECTED,
                        rationale=rationale,
                        payload_json=payload,
                    ),
                )
                if approve:
                    cur = cx.execute(
                        "UPDATE toolgate_approvals SET status='APPROVED', approval_audit_id=?, "
                        "approved_by=?, expires_at=? WHERE request_id=? AND status='PENDING'",
                        (audit_id, actor_id, expires.isoformat(), request_id),
                    )
                else:
                    cur = cx.execute(
                        "UPDATE toolgate_approvals SET status='REJECTED', rejection_audit_id=?, "
                        "rejected_by=? WHERE request_id=? AND status='PENDING'",
                        (audit_id, actor_id, request_id),
                    )
                if cur.rowcount != 1:
                    # Lost a race the status check could not see; raising
                    # rolls back the audit row written above.
                    raise ToolGateError(f"Request {request_id!r} is already decided.")
                return audit_id


class ToolGateClient:
    """Thin HTTP client for ``POST /gate/tool-call``."""

    def __init__(
        self,
        base_url: str,
        actor_id: str,
        *,
        auth_token: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ToolGateError(
                f"ToolGateClient base_url must use http:// or https://, got {base_url!r}."
            )
        self.base_url = base_url.rstrip("/")
        self.actor_id = actor_id
        self.auth_token = auth_token
        self.timeout = timeout

    def decide(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
        *,
        session_id: str | None = None,
        tool_use_id: str | None = None,
        harness: str | None = None,
    ) -> ToolDecision:
        body: dict[str, Any] = {"tool_name": tool_name, "tool_input": tool_input}
        if session_id is not None:
            body["session_id"] = session_id
        if tool_use_id is not None:
            body["tool_use_id"] = tool_use_id
        if harness is not None:
            body["harness"] = harness

        headers = {
            "Content-Type": "application/json",
            "X-Actor-Id": self.actor_id,
        }
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        req = urllib.request.Request(
            f"{self.base_url}/gate/tool-call",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ToolGateError(
                f"POST /gate/tool-call failed with HTTP {exc.code}: {detail}"
            ) from exc
        except (urllib.error.URLError, ValueError) as exc:
            raise ToolGateError(f"POST /gate/tool-call failed: {exc}") from exc

        return ToolDecision(
            decision=raw["decision"],
            reason=raw["reason"],
            rule_text=raw["rule_text"],
            rule_source=raw["rule_source"],
            detail=raw.get("detail", ""),
            audit_id=raw.get("audit_id"),
            request_id=raw.get("request_id"),
            rejected_request_id=raw.get("rejected_request_id"),
            rejection_rationale=raw.get("rejection_rationale"),
        )


__all__ = [
    "APPROVAL_TTL",
    "EVENT_TYPES",
    "ApprovalLookupStatus",
    "RejectionLookupStatus",
    "ToolCall",
    "ToolDecision",
    "ToolGate",
    "ToolGateClient",
    "ToolGateError",
    "ToolGateMap",
    "ToolRule",
    "approval_key",
    "extract",
    "load_map",
]
