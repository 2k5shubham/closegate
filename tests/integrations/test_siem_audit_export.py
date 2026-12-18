"""Tests for examples/siem-audit-export/export_audit_jsonl.py.

The exporter is a standalone example script (stdlib only), so it is
loaded by path. These run in the default suite: no extra dependencies.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sqlite3
from pathlib import Path

import pytest
from closegate_engine.config import EngineSettings, load_matching_spec
from closegate_engine.domain.errors import PolicyViolation
from closegate_engine.domain.models import Actor, ActorKind
from closegate_engine.engine.service import ReconciliationService
from closegate_engine.store import db as dbmod
from closegate_engine.store.repos import ActorRepo
from closegate_engine.store.seed import load_entries_into_db

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "examples" / "siem-audit-export" / "export_audit_jsonl.py"
_spec = importlib.util.spec_from_file_location("export_audit_jsonl", SCRIPT)
exporter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(exporter)

ENGINE = Actor(id="engine:v1", kind=ActorKind.ENGINE, display_name="Engine")
AGENT = Actor(id="llm:siem-test", kind=ActorKind.LLM, display_name="Agent")


@pytest.fixture(scope="module")
def populated(tmp_path_factory) -> Path:
    """Recon pass + agent refusals (always-human account, materiality) + one policy violation.

    Built once per module: the exporter only reads the DB.
    """
    settings = EngineSettings(
        db_path=tmp_path_factory.mktemp("siem") / "recon.db", seed_dir=REPO_ROOT / "seed"
    )
    cx = dbmod.connect(settings.db_path)
    dbmod.apply_schema(cx)
    load_entries_into_db(cx, settings)
    ActorRepo.upsert(cx, AGENT)
    cx.commit()
    cx.close()

    service = ReconciliationService(settings, load_matching_spec(settings.matching_spec_path))
    service.run_recon_pass(ENGINE)

    cx = sqlite3.connect(settings.db_path)
    forced = cx.execute(
        "SELECT m.id FROM matches m JOIN entries e ON e.entry_id = m.gl_entry_id "
        "WHERE m.state = 'PROPOSED_MATCH' AND e.account_code = '1030' LIMIT 1"
    ).fetchone()[0]
    big = cx.execute(
        "SELECT m.id FROM matches m JOIN entries e ON e.entry_id = m.gl_entry_id "
        "WHERE m.state = 'PROPOSED_MATCH' AND e.account_code != '1030' "
        "AND CAST(m.amount_usd AS REAL) > 10000 LIMIT 1"
    ).fetchone()[0]
    small = cx.execute(
        "SELECT m.id FROM matches m JOIN entries e ON e.entry_id = m.gl_entry_id "
        "WHERE m.state = 'PROPOSED_MATCH' AND m.source = 'engine' AND e.account_code != '1030' "
        "AND CAST(m.amount_usd AS REAL) <= 10000 LIMIT 1"
    ).fetchone()[0]
    cx.close()

    held = service.confirm_match(forced, AGENT, rationale="agent thinks it matches")
    assert held.requires_human_approval
    # Above materiality an LLM actor is routed to a human, rationale or not (#2).
    assert service.confirm_match(big, AGENT, rationale=None).requires_human_approval
    with pytest.raises(PolicyViolation):
        service.reject_match(small, AGENT, rationale="")  # engine-source reject, no rationale
    return settings.db_path


def _export(db: Path, after_id: int = 0) -> tuple[list[dict], int]:
    buf = io.StringIO()
    last = exporter.export(db, buf, after_id=after_id)
    return [json.loads(line) for line in buf.getvalue().splitlines()], last


def test_every_row_exported_as_ecs_jsonl(populated: Path) -> None:
    docs, last = _export(populated)
    total = sqlite3.connect(populated).execute("SELECT COUNT(*), MAX(id) FROM audit_events")
    count, max_id = total.fetchone()
    assert len(docs) == count and last == max_id
    seqs = [d["event"]["sequence"] for d in docs]
    assert seqs == sorted(seqs)
    for d in docs:
        assert d["@timestamp"].endswith("Z")
        assert d["ecs"]["version"] == exporter.ECS_VERSION
        assert d["event"]["kind"] == "event"
        assert d["event"]["dataset"] == "closegate.audit"
        assert d["user"]["id"]
        assert d["closegate"]["actor"]["kind"] in {"human", "llm", "engine"}


def test_policy_outcomes_and_verbatim_rule_text(populated: Path) -> None:
    docs, _ = _export(populated)
    agent_docs = [d for d in docs if d["user"]["id"] == AGENT.id]
    held = next(d for d in agent_docs if d["event"]["action"] == "APPROVAL_REQUIRED")
    assert held["event"]["type"] == ["denied"] and held["event"]["outcome"] == "unknown"
    assert held["closegate"]["policy"]["reason"] == "ACCOUNT_FORCED_HUMAN"
    assert "always require human review" in held["rule"]["description"]
    assert held["closegate"]["actor"]["kind"] == "llm"

    denied = next(d for d in agent_docs if d["event"]["action"] == "POLICY_VIOLATION")
    assert denied["event"]["outcome"] == "failure"
    assert denied["rule"]["name"] == "MISSING_RATIONALE"
    assert denied["rule"]["reference"].startswith("pe-brief.md#")

    proposed = next(d for d in docs if d["event"]["action"] == "MATCH_PROPOSED")
    assert proposed["event"]["type"] == ["change"]
    assert proposed["closegate"]["after_state"] == "PROPOSED_MATCH"


def test_incremental_cursor(populated: Path) -> None:
    docs, last = _export(populated)
    cut = docs[len(docs) // 2]["event"]["sequence"]
    tail, tail_last = _export(populated, after_id=cut)
    assert [d["event"]["sequence"] for d in tail] == [
        d["event"]["sequence"] for d in docs if d["event"]["sequence"] > cut
    ]
    assert tail_last == last
    empty, unchanged = _export(populated, after_id=last)
    assert empty == [] and unchanged == last


def test_cli_appends_and_reports_cursor(populated: Path, tmp_path: Path, capsys) -> None:
    out = tmp_path / "audit.jsonl"
    assert exporter.main(["--db", str(populated), "--out", str(out), "--limit", "5"]) == 0
    assert "last_exported_id=" in capsys.readouterr().err
    assert len(out.read_text().splitlines()) == 5


def test_export_is_read_only(populated: Path) -> None:
    before = sqlite3.connect(populated).execute("SELECT COUNT(*) FROM audit_events").fetchone()
    _export(populated)
    after = sqlite3.connect(populated).execute("SELECT COUNT(*) FROM audit_events").fetchone()
    assert before == after
