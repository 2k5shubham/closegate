"""End-to-end multi-jurisdiction reference workflow tests (M7 E.3).

Exercises the apac-holdco seed pack + the IC matcher + the multi-tz
overlap detection + per-entity policy overrides as a single integration
unit. Skipped if the apac-holdco seed pack hasn't been generated yet
(it's a developer-time artefact, not committed unless explicitly
regenerated).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from closegate_engine.config import EngineSettings
from closegate_engine.domain.models import Entry, EntrySide, EntryState
from closegate_engine.engine.matchers.intercompany import (
    AccountCodePairMatcher,
    get_ic_matcher,
)
from closegate_engine.store import db as dbmod
from closegate_engine.store.seed import load_entries_into_db
from closegate_policy.entity_overlap import (
    detect_overlap_windows,
    parse_entities_from_dicts,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
APAC_HOLDCO = REPO_ROOT / "seeds" / "apac-holdco"


def _seed_pack_available() -> bool:
    return APAC_HOLDCO.is_dir() and (APAC_HOLDCO / "entities.json").is_file()


pytestmark = pytest.mark.skipif(
    not _seed_pack_available(),
    reason="apac-holdco seed pack not generated; run "
    "`python -m seeds.generator --pack apac-holdco --seed 42 "
    "--out seeds/apac-holdco`",
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    db = tmp_path / "recon.db"
    cx = dbmod.connect(db)
    try:
        dbmod.apply_schema(cx)
    finally:
        cx.close()
    return db


@pytest.fixture
def settings(db_path: Path) -> EngineSettings:
    return EngineSettings(db_path=db_path, seed_dir=APAC_HOLDCO)


def _load_pack(settings: EngineSettings) -> list[Entry]:
    cx = dbmod.connect(settings.db_path)
    try:
        load_entries_into_db(cx, settings)
        rows = cx.execute("SELECT * FROM entries").fetchall()
    finally:
        cx.close()
    from datetime import datetime
    from decimal import Decimal

    entries: list[Entry] = []
    for r in rows:
        try:
            entries.append(
                Entry(
                    entry_id=r["entry_id"],
                    side=EntrySide(r["side"]),
                    account_code=r["account_code"],
                    account_name=r["account_name"],
                    amount=Decimal(str(r["amount"])),
                    currency=r["currency"],
                    counterparty=r["counterparty"],
                    reference=r["reference"],
                    ts=datetime.fromisoformat(r["ts"]),
                    state=EntryState(r["state"]),
                )
            )
        except Exception:
            continue
    return entries


# --- Smoke tests on the pack itself ----------------------------------------


def test_pack_has_five_entities(settings):
    entities = json.loads(settings.entities_path.read_text())
    ids = {e["entity_id"] for e in entities}
    assert ids == {"us-parent", "jp-sub", "in-sub", "au-sub", "sg-sub"}


def test_pack_entities_carry_required_fields(settings):
    entities = json.loads(settings.entities_path.read_text())
    for e in entities:
        assert "timezone" in e
        assert "cutoff_time" in e
        assert "calendar" in e
        assert "base_currency" in e


# --- IC matcher integration -------------------------------------------------


def test_account_code_pair_matcher_finds_ic_pairs(settings):
    entries = _load_pack(settings)
    entities = json.loads(settings.entities_path.read_text())
    matcher = AccountCodePairMatcher()
    pairs = matcher.find_pairs(entries, entities)
    assert len(pairs) > 0, "expected synthetic IC pairs in apac-holdco"
    # All pairs originate at us-parent (it's the only entity with 1500-X accounts).
    assert all(p.from_entity_id == "us-parent" for p in pairs)
    # The 4 subs each appear as a destination.
    to_entities = {p.to_entity_id for p in pairs}
    assert to_entities == {"jp-sub", "in-sub", "au-sub", "sg-sub"}


def test_ic_matcher_default_is_noop_with_no_env(monkeypatch, settings):
    monkeypatch.delenv("CLOSEGATE_IC_MATCHER", raising=False)
    entries = _load_pack(settings)
    entities = json.loads(settings.entities_path.read_text())
    matcher = get_ic_matcher()  # reads env, defaults to "none"
    pairs = matcher.find_pairs(entries, entities)
    assert pairs == []


# --- Multi-tz overlap detection --------------------------------------------


def test_apac_holdco_produces_overlap_windows(settings):
    """5 entities with 4 distinct cutoffs → multiple overlap windows on month-end."""
    entities_data = json.loads(settings.entities_path.read_text())
    entities = parse_entities_from_dicts(entities_data)
    period_end = date(2026, 5, 31)
    analysis = detect_overlap_windows(entities, period_end)
    assert analysis.has_overlap, "5-entity APAC pack should produce overlap windows"
    assert len(analysis.entity_closes) == 5


# --- Per-entity policy override exercises the gate -------------------------


def test_per_entity_materiality_routes_jp_above_us():
    """A $7K transaction is below US 10K materiality but above JP ~$6.7K equivalent.

    Exercises the M7 A.7 per-entity override + the multi-jurisdiction
    pack's entity-level threshold differences.
    """
    from decimal import Decimal

    from closegate_policy.gate import (
        Action,
        ActorContext,
        MatchContext,
        PolicyClause,
        PolicyConfig,
        PolicyReason,
        RequireHumanApproval,
        evaluate,
    )

    config = PolicyConfig(
        materiality_threshold_usd=Decimal("10000"),
        always_human_accounts=frozenset(),
        no_auto_confirm_match_types=frozenset(),
        clauses={r: PolicyClause(reason=r, rule_text="t", rule_source="t") for r in PolicyReason},
        strategy_clauses_by_match_type={},
        entity_materiality_overrides={
            "us-parent": Decimal("10000"),
            "jp-sub": Decimal("6700"),
            "in-sub": Decimal("6000"),
            "au-sub": Decimal("6500"),
            "sg-sub": Decimal("7500"),
        },
    )
    match = MatchContext(
        match_id="M",
        state="PROPOSED_MATCH",
        proposed_by="engine:v1",
        source="engine",
        match_type="exact_match",
        amount_usd=Decimal("7000"),
        entity_id="jp-sub",
    )
    actor = ActorContext(id="engine:auto-confirm", kind="engine")
    decision = evaluate(
        action=Action.CONFIRM,
        match=match,
        actor=actor,
        match_account_codes=frozenset(),
        rationale=None,
        config=config,
    )
    # $7K > JP override ($6.7K), so HITL required.
    assert isinstance(decision, RequireHumanApproval)


# --- demo CLI smoke test ---------------------------------------------------


def test_demo_multi_jurisdiction_cli_emits_json(tmp_path, monkeypatch):
    """`closegate-engine demo multi-jurisdiction --json` runs cleanly."""
    monkeypatch.chdir(REPO_ROOT)
    # Use a temp DB to avoid clobbering the user's data/recon.db.
    monkeypatch.setenv("CLOSEGATE_DB_PATH", str(tmp_path / "test_demo.db"))
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "closegate_engine.cli",
            "demo",
            "multi-jurisdiction",
            "--pack",
            "apac-holdco",
            "--ic-matcher",
            "account_code_pair",
            "--json",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    # Stdout should contain a JSON object with the expected keys.
    out = result.stdout
    assert '"pack":' in out
    assert '"apac-holdco"' in out
    assert '"ic_matcher":' in out
    assert '"multi_tz_overlap":' in out
