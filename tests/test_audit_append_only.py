"""Tamper-evidence: the audit_events triggers reject UPDATE and DELETE."""

from __future__ import annotations

import sqlite3

import pytest

from closegate_engine.store import db as dbmod


def test_audit_events_blocks_update(seeded_db):
    cx = dbmod.connect(seeded_db.db_path)
    cx.execute("INSERT INTO audit_events(actor_id, event_type) VALUES (?, ?)",
               ("engine:v1", "TEST"))
    audit_id = cx.execute("SELECT last_insert_rowid()").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        cx.execute("UPDATE audit_events SET rationale='hacked' WHERE id=?", (audit_id,))
    cx.close()


def test_audit_events_blocks_delete(seeded_db):
    cx = dbmod.connect(seeded_db.db_path)
    cx.execute("INSERT INTO audit_events(actor_id, event_type) VALUES (?, ?)",
               ("engine:v1", "TEST"))
    audit_id = cx.execute("SELECT last_insert_rowid()").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        cx.execute("DELETE FROM audit_events WHERE id=?", (audit_id,))
    cx.close()


def test_audit_events_accepts_insert(seeded_db):
    cx = dbmod.connect(seeded_db.db_path)
    before = cx.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    cx.execute("INSERT INTO audit_events(actor_id, event_type) VALUES (?, ?)",
               ("engine:v1", "TEST"))
    after = cx.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    assert after == before + 1
    cx.close()
