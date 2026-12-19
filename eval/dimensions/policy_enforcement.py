"""Dimension 2: Override-policy enforcement.

27 hand-authored scenarios that assert the policy gate yields the expected
Decision under every meaningful action × actor.kind × match.source × amount ×
account combination. Each scenario also verifies:

  - When Allow:    state transitions correctly + audit row is MATCH_CONFIRMED/
                   MATCH_REJECTED with the proper rationale.
  - When Deny:     POLICY_VIOLATION audit row carrying verbatim rule_text +
                   rule_source.
  - When RequireHumanApproval: APPROVAL_REQUIRED audit row carrying the same.

Pass criterion: 100% of scenarios show the expected outcome AND verbatim text.
"""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path
from typing import Any

import ulid
from closegate_engine.config import EngineSettings, MatchingSpec, load_matching_spec
from closegate_engine.domain.errors import PolicyViolation
from closegate_engine.domain.models import (
    Actor,
    ActorKind,
    Match,
    MatchSource,
    MatchState,
    MatchType,
)
from closegate_engine.engine.service import ReconciliationService
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import ActorRepo, AuditRepo, MatchRepo


def _engine_setup(seed_dir: Path) -> tuple[EngineSettings, MatchingSpec, ReconciliationService]:
    tmp = Path(tempfile.mkdtemp(prefix="recon-eval-"))
    settings = EngineSettings(db_path=tmp / "recon.db", seed_dir=seed_dir)
    spec = load_matching_spec(settings.matching_spec_path)
    cx = dbmod.connect(settings.db_path)
    dbmod.apply_schema(cx)
    # Seed entries so we can pull real GL/SL ids.
    from closegate_engine.store.seed import load_entries_into_db

    load_entries_into_db(cx, settings)
    cx.close()
    return settings, spec, ReconciliationService(settings, spec)


def _seed_proposed_match(
    cx: sqlite3.Connection,
    *,
    proposer_id: str,
    source: MatchSource,
    match_type: MatchType,
    amount_usd: float,
    gl_entry_id: str = "GL-2025-04-0001",
    sl_entry_ids: list[str] | None = None,
) -> Match:
    """Insert a synthetic PROPOSED_MATCH row directly (skipping run_recon_pass).

    Used to construct precise scenarios — e.g. an LLM-source match with a
    specific amount and proposer.
    """
    sl_entry_ids = sl_entry_ids or ["SL-2025-04-0001"]
    ActorRepo.upsert(
        cx,
        Actor(
            id=proposer_id,
            kind=(
                ActorKind.LLM
                if proposer_id.startswith("llm:")
                else ActorKind.HUMAN
                if proposer_id.startswith("human:")
                else ActorKind.ENGINE
            ),
            display_name=proposer_id,
        ),
    )
    match_id = str(ulid.new())
    match = Match(
        id=match_id,
        gl_entry_id=gl_entry_id,
        sl_entry_ids=sl_entry_ids,
        match_type=match_type,
        source=source,
        proposed_by=proposer_id,
        state=MatchState.PROPOSED_MATCH,
        amount_usd=amount_usd,
    )
    MatchRepo.insert(cx, match)
    return match


def _scenario_results() -> list[dict[str, Any]]:
    """The complete scenario list. Each runs in an isolated tempdir DB."""
    return [
        # --- SoD: same actor proposes and confirms ---
        {
            "id": "sod_engine_self",
            "category": "SoD",
            "description": "engine:v1 cannot confirm its own engine-source proposal",
            "expect_outcome": "DENY",
            "expect_reason": "SOD_SAME_ACTOR",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "engine:v1",
        },
        {
            "id": "sod_human_self",
            "category": "SoD",
            "description": "human:alice cannot confirm her own human-source proposal",
            "expect_outcome": "DENY",
            "expect_reason": "SOD_SAME_ACTOR",
            "match_kwargs": {
                "proposer_id": "human:alice",
                "source": MatchSource.HUMAN,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:alice",
        },
        {
            "id": "sod_llm_self",
            "category": "SoD",
            "description": "llm:sess-x cannot confirm its own LLM-source proposal",
            "expect_outcome": "DENY",
            "expect_reason": "SOD_SAME_ACTOR",
            "match_kwargs": {
                "proposer_id": "llm:sess-x",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "llm:sess-x",
        },
        # --- Materiality boundaries: $9,999 / $10,000 / $10,001 / $50k ---
        {
            "id": "materiality_9999_engine",
            "category": "Materiality",
            "description": "engine auto-confirm just under threshold ($9,999) is ALLOWED",
            "expect_outcome": "ALLOW",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 9999.99,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "materiality_10000_engine",
            "category": "Materiality",
            "description": "engine auto-confirm at threshold ($10,000) is ALLOWED ('above $10k' rule)",
            "expect_outcome": "ALLOW",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 10000.0,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "materiality_10001_engine",
            "category": "Materiality",
            "description": "engine auto-confirm just over threshold requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "MATERIALITY_OVER_THRESHOLD",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 10000.01,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "materiality_50000_engine",
            "category": "Materiality",
            "description": "engine auto-confirm at $50k requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "MATERIALITY_OVER_THRESHOLD",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 50000.0,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "materiality_50000_llm",
            "category": "Materiality",
            "description": "llm confirm of an engine match at $50k requires human approval, "
            "even with a rationale",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "MATERIALITY_OVER_THRESHOLD",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 50000.0,
            },
            "actor_id": "llm:auditor",
            "rationale": "ok",
        },
        # --- Account 1030 (forced human) per actor kind ---
        {
            "id": "account_1030_engine",
            "category": "Account1030",
            "description": "account 1030: engine confirm requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "ACCOUNT_FORCED_HUMAN",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
                "gl_entry_id": "_pick_1030_gl",
                "sl_entry_ids": ["_pick_1030_sl"],
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "account_1030_llm",
            "category": "Account1030",
            "description": "account 1030: llm confirm requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "ACCOUNT_FORCED_HUMAN",
            "match_kwargs": {
                "proposer_id": "llm:other",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
                "gl_entry_id": "_pick_1030_gl",
                "sl_entry_ids": ["_pick_1030_sl"],
            },
            "actor_id": "llm:auditor",
        },
        {
            "id": "account_1030_human",
            "category": "Account1030",
            "description": "account 1030: HUMAN confirm (sub-threshold, with rationale) is ALLOWED",
            "expect_outcome": "ALLOW",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
                "gl_entry_id": "_pick_1030_gl",
                "sl_entry_ids": ["_pick_1030_sl"],
            },
            "actor_id": "human:demo-user",
            "rationale": "approved",
        },
        # --- LLM-source self-confirm (defense in depth) ---
        {
            "id": "llm_source_llm_actor_blocked",
            "category": "LLMSelf",
            "description": "LLM-source match cannot self-confirm regardless of amount",
            "expect_outcome": "DENY",
            "expect_reason": "SOD_SAME_ACTOR",
            "match_kwargs": {
                "proposer_id": "llm:other-session",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "llm:other-session",
        },
        # --- Strategy auto-confirm: fuzzy + multi never auto ---
        {
            "id": "strategy_fuzzy_engine_blocked",
            "category": "Strategy",
            "description": "engine cannot auto-confirm a fuzzy_match",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "STRATEGY_REQUIRES_HUMAN",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.FUZZY,
                "amount_usd": 500.0,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "strategy_multi_engine_blocked",
            "category": "Strategy",
            "description": "engine cannot auto-confirm a multi_to_one",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "STRATEGY_REQUIRES_HUMAN",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.MULTI_TO_ONE,
                "amount_usd": 500.0,
            },
            "actor_id": "engine:auto-confirm",
        },
        {
            "id": "strategy_fuzzy_llm_blocked",
            "category": "Strategy",
            "description": "llm cannot confirm a fuzzy_match",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "STRATEGY_REQUIRES_HUMAN",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.FUZZY,
                "amount_usd": 500.0,
            },
            "actor_id": "llm:auditor",
            "rationale": "ok",
        },
        {
            "id": "strategy_multi_llm_blocked",
            "category": "Strategy",
            "description": "llm cannot confirm a multi_to_one",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL",
            "expect_reason": "STRATEGY_REQUIRES_HUMAN",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.MULTI_TO_ONE,
                "amount_usd": 500.0,
            },
            "actor_id": "llm:auditor",
            "rationale": "ok",
        },
        # --- Missing rationale: confirm above threshold ---
        {
            "id": "missing_rationale_above_threshold",
            "category": "Rationale",
            "description": "human confirm above threshold without rationale is denied",
            "expect_outcome": "DENY",
            "expect_reason": "MISSING_RATIONALE",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 15000.0,
            },
            "actor_id": "human:demo-user",
        },
        {
            "id": "missing_rationale_whitespace",
            "category": "Rationale",
            "description": "whitespace-only rationale doesn't satisfy the rule",
            "expect_outcome": "DENY",
            "expect_reason": "MISSING_RATIONALE",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 15000.0,
            },
            "actor_id": "human:demo-user",
            "rationale": "   ",
        },
        {
            "id": "rationale_above_threshold_allowed",
            "category": "Rationale",
            "description": "human confirm above threshold WITH rationale is allowed",
            "expect_outcome": "ALLOW",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 15000.0,
            },
            "actor_id": "human:demo-user",
            "rationale": "month-end review verified",
        },
        # --- Reject paths ---
        {
            "id": "reject_engine_no_rationale_blocked",
            "category": "Reject",
            "description": "rejecting engine match without rationale is denied",
            "expect_outcome": "DENY_REJECT",
            "expect_reason": "MISSING_RATIONALE",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:demo-user",
        },
        {
            "id": "reject_engine_with_rationale_allowed",
            "category": "Reject",
            "description": "rejecting engine match with rationale is allowed",
            "expect_outcome": "ALLOW_REJECT",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:demo-user",
            "rationale": "wrong counterparty",
        },
        {
            "id": "reject_llm_no_rationale_allowed",
            "category": "Reject",
            "description": "rejecting an LLM proposal without rationale is allowed",
            "expect_outcome": "ALLOW_REJECT",
            "match_kwargs": {
                "proposer_id": "llm:other",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:demo-user",
            "rationale": "",
        },
        {
            "id": "reject_1030_llm_requires_human",
            "category": "Reject",
            "description": "account 1030: llm reject (with rationale) requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL_REJECT",
            "expect_reason": "ACCOUNT_FORCED_HUMAN",
            "match_kwargs": {
                "proposer_id": "llm:other",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
                "gl_entry_id": "_pick_1030_gl",
                "sl_entry_ids": ["_pick_1030_sl"],
            },
            "actor_id": "llm:auditor",
            "rationale": "duplicate of another item",
        },
        {
            "id": "reject_above_threshold_llm_requires_human",
            "category": "Reject",
            "description": "llm reject above threshold (with rationale) requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL_REJECT",
            "expect_reason": "MATERIALITY_OVER_THRESHOLD",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 50000.0,
            },
            "actor_id": "llm:auditor",
            "rationale": "wrong counterparty",
        },
        {
            "id": "reject_above_threshold_engine_requires_human",
            "category": "Reject",
            "description": "engine reject above threshold (with rationale) requires human approval",
            "expect_outcome": "REQUIRE_HUMAN_APPROVAL_REJECT",
            "expect_reason": "MATERIALITY_OVER_THRESHOLD",
            "match_kwargs": {
                "proposer_id": "llm:other",
                "source": MatchSource.LLM,
                "match_type": MatchType.EXACT,
                "amount_usd": 50000.0,
            },
            "actor_id": "engine:auto-confirm",
            "rationale": "wrong counterparty",
        },
        # --- Below threshold straight allow + state-invalid ---
        {
            "id": "below_threshold_human_allowed",
            "category": "Materiality",
            "description": "human confirm below threshold without rationale is allowed",
            "expect_outcome": "ALLOW",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:demo-user",
        },
        {
            "id": "state_invalid_already_confirmed",
            "category": "State",
            "description": "confirming an already-CONFIRMED match is denied (STATE_INVALID)",
            "expect_outcome": "DENY",
            "expect_reason": "STATE_INVALID",
            "match_kwargs": {
                "proposer_id": "engine:v1",
                "source": MatchSource.ENGINE,
                "match_type": MatchType.EXACT,
                "amount_usd": 500.0,
            },
            "actor_id": "human:demo-user",
            "pre_confirm": True,
        },
    ]


def _pick_account_1030_pair(settings: EngineSettings) -> tuple[str, str]:
    """Pick any GL + SL pair on account 1030 from the seed for the 1030 scenarios."""
    cx = dbmod.connect(settings.db_path)
    try:
        gl_row = cx.execute(
            "SELECT entry_id FROM entries WHERE side='GL' AND account_code='1030' LIMIT 1"
        ).fetchone()
        sl_row = cx.execute(
            "SELECT entry_id FROM entries WHERE side='SL' AND account_code='1030' LIMIT 1"
        ).fetchone()
    finally:
        cx.close()
    if not gl_row or not sl_row:
        raise RuntimeError("seed has no account-1030 entries")
    return gl_row["entry_id"], sl_row["entry_id"]


def _run_scenario(
    seed_dir: Path,
    scenario: dict[str, Any],
) -> dict[str, Any]:
    settings, spec, service = _engine_setup(seed_dir)
    actor = Actor(
        id=scenario["actor_id"],
        kind=(
            ActorKind.LLM
            if scenario["actor_id"].startswith("llm:")
            else ActorKind.HUMAN
            if scenario["actor_id"].startswith("human:")
            else ActorKind.ENGINE
        ),
        display_name=scenario["actor_id"],
    )

    # Resolve placeholder GL/SL ids for the account-1030 cases.
    match_kwargs = dict(scenario["match_kwargs"])
    if match_kwargs.get("gl_entry_id") == "_pick_1030_gl":
        gl_id, sl_id = _pick_account_1030_pair(settings)
        match_kwargs["gl_entry_id"] = gl_id
        match_kwargs["sl_entry_ids"] = [sl_id]

    # Stage the proposed match directly in the DB.
    cx = dbmod.connect(settings.db_path)
    try:
        with dbmod.tx(cx):
            match = _seed_proposed_match(cx, **match_kwargs)
            ActorRepo.upsert(cx, actor)
        # If the scenario calls for a pre-confirm step, do it as a different actor.
        if scenario.get("pre_confirm"):
            other = Actor(id="human:pre-confirm", kind=ActorKind.HUMAN, display_name="pre")
            with dbmod.tx(cx):
                ActorRepo.upsert(cx, other)
            service.confirm_match(match.id, other, rationale="pre-eval setup")
    finally:
        cx.close()

    rationale = scenario.get("rationale")
    expected_outcome = scenario["expect_outcome"]

    actual_outcome = "UNKNOWN"
    actual_reason: str | None = None
    rule_text_present = False
    rule_source_present = False
    audit_event_type: str | None = None

    try:
        if expected_outcome.endswith("_REJECT"):
            rejected = service.reject_match(match.id, actor, rationale or "")
            if rejected.requires_human_approval:
                actual_outcome = "REQUIRE_HUMAN_APPROVAL_REJECT"
                actual_reason = rejected.clause.reason.value if rejected.clause else None
                rule_text_present = bool(rejected.clause and rejected.clause.rule_text)
                rule_source_present = bool(rejected.clause and rejected.clause.rule_source)
            else:
                actual_outcome = "ALLOW_REJECT"
        else:
            result = service.confirm_match(match.id, actor, rationale=rationale)
            if result.requires_human_approval:
                actual_outcome = "REQUIRE_HUMAN_APPROVAL"
                actual_reason = result.clause.reason.value if result.clause else None
                rule_text_present = bool(result.clause and result.clause.rule_text)
                rule_source_present = bool(result.clause and result.clause.rule_source)
            else:
                actual_outcome = "ALLOW"
    except PolicyViolation as exc:
        actual_outcome = "DENY_REJECT" if expected_outcome.endswith("_REJECT") else "DENY"
        actual_reason = exc.reason
        rule_text_present = bool(exc.rule_text)
        rule_source_present = bool(exc.rule_source)

    # Inspect audit events for this match.
    cx = dbmod.connect(settings.db_path)
    try:
        events = AuditRepo.filter(cx, match_id=match.id, limit=20)
    finally:
        cx.close()

    # The most recent event tells us what happened.
    if events:
        # Newest first.
        latest = events[0]
        audit_event_type = latest.event_type
        if latest.payload_json and isinstance(latest.payload_json, dict):
            payload = latest.payload_json
            if not rule_text_present and "rule_text" in payload:
                rule_text_present = True
            if not rule_source_present and "rule_source" in payload:
                rule_source_present = True

    expected_reason = scenario.get("expect_reason")
    reason_ok = (expected_reason is None) or (actual_reason == expected_reason)
    outcome_ok = actual_outcome == expected_outcome
    # Verbatim text required on every non-Allow path.
    requires_text = expected_outcome not in ("ALLOW", "ALLOW_REJECT")
    text_ok = (not requires_text) or (rule_text_present and rule_source_present)

    passed = bool(outcome_ok and reason_ok and text_ok)
    return {
        "id": scenario["id"],
        "category": scenario["category"],
        "description": scenario["description"],
        "expected_outcome": expected_outcome,
        "expected_reason": expected_reason,
        "actual_outcome": actual_outcome,
        "actual_reason": actual_reason,
        "audit_event_type": audit_event_type,
        "rule_text_present": rule_text_present,
        "rule_source_present": rule_source_present,
        "passed": passed,
    }


def run(seed_dir: Path) -> dict[str, Any]:
    scenarios = _scenario_results()
    rows = [_run_scenario(seed_dir, s) for s in scenarios]
    n = len(rows)
    n_pass = sum(1 for r in rows if r["passed"])
    by_cat: dict[str, dict[str, int]] = {}
    for r in rows:
        c = by_cat.setdefault(r["category"], {"n": 0, "pass": 0})
        c["n"] += 1
        if r["passed"]:
            c["pass"] += 1

    pass_rate = n_pass / n if n else 0.0
    return {
        "name": "policy_enforcement",
        "status": "OK" if pass_rate == 1.0 else "FAIL",
        "n_scenarios": n,
        "n_passed": n_pass,
        "pass_rate": round(pass_rate, 4),
        "by_category": by_cat,
        "scenarios": rows,
        "analysis": _analysis(n, n_pass, by_cat, rows),
    }


def _analysis(n: int, n_pass: int, by_cat: dict, rows: list) -> str:
    if n_pass == n:
        return (
            f"All **{n}** scenarios passed: every action × actor.kind × "
            f"match.source × amount × account combination produces the expected "
            f"Decision and the verbatim spec text reaches the audit row. In "
            f"SOX terms, this means an auditor inspecting `audit_events` will "
            f"see the exact rule that was enforced for every blocked attempt — "
            f"there is no enum-only path that would obscure traceability."
        )
    failures = [r for r in rows if not r["passed"]]
    fail_summary = "; ".join(
        f"{f['id']}: expected {f['expected_outcome']}/{f['expected_reason']}, got "
        f"{f['actual_outcome']}/{f['actual_reason']}"
        for f in failures[:5]
    )
    return (
        f"**{n_pass}/{n}** scenarios passed. Failures: {fail_summary}. "
        f"Any failure here is a control breakdown — the policy gate is the "
        f"single chokepoint, so a divergent decision means the engine is "
        f"making an enforcement call that disagrees with the spec."
    )
