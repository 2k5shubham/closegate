"""Smoke + correctness tests for the SOC 2 helpers (M7 B.2 + B.3).

Coverage:
- ``build_evidence_bundle`` produces the expected 7 file names against
  a synthetic SQLite DB, handles missing outbox_events table gracefully,
  and the audit-event sample respects the time window.
- ``evaluate_monitor`` returns MISSING rows when no eval results exist,
  OK rows when summary.json's dimensions are OK, and overall_ok=False
  on a FAIL row.
- The zip writer round-trips bundle contents.
"""

from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

import pytest
from closegate_engine.soc2 import (
    build_evidence_bundle,
    evaluate_monitor,
    write_evidence_zip,
)


@pytest.fixture()
def synthetic_db(tmp_path: Path) -> Path:
    """A minimal SQLite with audit_events + outbox_events for evidence tests."""
    db_path = tmp_path / "recon.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            match_id TEXT,
            entry_id TEXT,
            rationale TEXT,
            payload_json TEXT
        );
        CREATE TABLE outbox_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            status TEXT NOT NULL,
            attempts INTEGER DEFAULT 0,
            error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    # 10 events: 3 inside window, 7 outside.
    inside_window = [
        ("2026-03-15T10:00:00Z", "human:alice", "MATCH_CONFIRMED"),
        ("2026-03-16T11:00:00Z", "llm:claude", "MATCH_PROPOSED"),
        ("2026-03-17T12:00:00Z", "system:sweeper", "SWEEPER_RUN_COMPLETED"),
    ]
    outside_window = [
        ("2025-12-01T10:00:00Z", "human:alice", "MATCH_CONFIRMED"),
        ("2025-12-02T10:00:00Z", "human:bob", "MATCH_REJECTED"),
        ("2026-05-01T10:00:00Z", "human:alice", "MATCH_CONFIRMED"),
    ]
    for ts, actor, etype in inside_window + outside_window:
        conn.execute(
            "INSERT INTO audit_events (ts, actor_id, event_type) VALUES (?, ?, ?)",
            (ts, actor, etype),
        )
    conn.execute(
        "INSERT INTO outbox_events (event_type, status, attempts, error, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (
            "MATCH_CONFIRMED",
            "DEAD_LETTER",
            5,
            "boom",
            "2026-03-15T10:00:00Z",
            "2026-03-15T11:00:00Z",
        ),
    )
    conn.commit()
    conn.close()
    return db_path


def test_evidence_bundle_writes_seven_named_files(synthetic_db: Path, tmp_path: Path) -> None:
    bundle = build_evidence_bundle(
        db_path=synthetic_db,
        repo_root=tmp_path,
        since="2026-03-01",
        until="2026-04-01",
        sample_size=500,
    )
    expected = {
        "audit_events_sample.csv",
        "actors.csv",
        "outbox_dead_letters.csv",
        "policy_yaml_versions.json",
        "eval_runs.json",
        "sweeper_runs.csv",
        "README.md",
    }
    assert set(bundle.files) == expected


def test_evidence_bundle_audit_sample_respects_window(synthetic_db: Path, tmp_path: Path) -> None:
    bundle = build_evidence_bundle(
        db_path=synthetic_db,
        repo_root=tmp_path,
        since="2026-03-01",
        until="2026-04-01",
        sample_size=500,
    )
    sample_csv = bundle.files["audit_events_sample.csv"].decode()
    # 3 rows in window + header
    lines = [ln for ln in sample_csv.splitlines() if ln.strip()]
    assert len(lines) == 4
    # All sampled timestamps must be in the window
    for line in lines[1:]:
        ts = line.split(",")[1]
        assert "2026-03-" in ts


def test_evidence_bundle_dead_letters_present(synthetic_db: Path, tmp_path: Path) -> None:
    bundle = build_evidence_bundle(
        db_path=synthetic_db,
        repo_root=tmp_path,
        since="2026-03-01",
        until="2026-04-01",
        sample_size=500,
    )
    dl = bundle.files["outbox_dead_letters.csv"].decode()
    assert "DEAD_LETTER" in dl
    assert "boom" in dl


def test_evidence_bundle_handles_missing_outbox_table(tmp_path: Path) -> None:
    """Older DBs without outbox_events should not break the export."""
    db_path = tmp_path / "minimal.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE audit_events (id INTEGER PRIMARY KEY, ts TEXT, actor_id TEXT, "
        "event_type TEXT, match_id TEXT, entry_id TEXT, rationale TEXT, payload_json TEXT)"
    )
    conn.commit()
    conn.close()
    bundle = build_evidence_bundle(
        db_path=db_path,
        repo_root=tmp_path,
        since="2026-01-01",
        until="2026-04-01",
        sample_size=10,
    )
    assert bundle.files["outbox_dead_letters.csv"].decode().strip().startswith("id,")


def test_write_evidence_zip_round_trip(synthetic_db: Path, tmp_path: Path) -> None:
    bundle = build_evidence_bundle(
        db_path=synthetic_db,
        repo_root=tmp_path,
        since="2026-03-01",
        until="2026-04-01",
        sample_size=500,
    )
    zip_path = tmp_path / "evidence.zip"
    write_evidence_zip(bundle, zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        assert set(zf.namelist()) == set(bundle.files)
        # README mentions the TSC mapping table
        assert b"TSC mapping" in zf.read("README.md")


def test_monitor_missing_eval_returns_failure(tmp_path: Path) -> None:
    """No evals/results/latest → all dimensions MISSING + overall_ok False."""
    report = evaluate_monitor(tmp_path)
    assert report.overall_ok is False
    assert {r.dimension for r in report.deterministic_rows} == {
        "matching_accuracy",
        "policy_enforcement",
        "latency",
    }
    assert all(r.status == "MISSING" for r in report.deterministic_rows)


def test_monitor_all_ok(tmp_path: Path) -> None:
    """When summary.json has OK status for all 3 deterministic dimensions."""
    latest = tmp_path / "evals" / "results" / "latest"
    latest.mkdir(parents=True)
    (latest / "summary.json").write_text(
        json.dumps(
            {
                "dimensions": [
                    {"name": "matching_accuracy", "status": "OK", "macro_f1": 0.98, "n_cases": 25},
                    {
                        "name": "policy_enforcement",
                        "status": "OK",
                        "pass_rate": 1.0,
                        "n_scenarios": 30,
                    },
                    {"name": "latency", "status": "OK", "analysis": "p95 under target"},
                ]
            }
        )
    )
    report = evaluate_monitor(tmp_path)
    assert report.overall_ok is True
    assert all(r.status == "OK" for r in report.deterministic_rows)


def test_monitor_fail_dimension_blocks_overall_ok(tmp_path: Path) -> None:
    latest = tmp_path / "evals" / "results" / "latest"
    latest.mkdir(parents=True)
    (latest / "summary.json").write_text(
        json.dumps(
            {
                "dimensions": [
                    {
                        "name": "matching_accuracy",
                        "status": "FAIL",
                        "macro_f1": 0.72,
                        "n_cases": 25,
                    },
                    {
                        "name": "policy_enforcement",
                        "status": "OK",
                        "pass_rate": 1.0,
                        "n_scenarios": 30,
                    },
                    {"name": "latency", "status": "OK", "analysis": "ok"},
                ]
            }
        )
    )
    report = evaluate_monitor(tmp_path)
    assert report.overall_ok is False
    statuses = {r.dimension: r.status for r in report.deterministic_rows}
    assert statuses["matching_accuracy"] == "FAIL"
    assert statuses["policy_enforcement"] == "OK"
