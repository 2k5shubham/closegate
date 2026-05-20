"""Tests for the v1.0 StorageBackend Protocol (Phase 1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from closegate_engine.store.backend import (
    PostgresBackend,
    PostgresBackendNotImplemented,
    SQLiteBackend,
    StorageBackend,
    get_backend,
    register_backend,
)


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


def test_sqlite_backend_satisfies_protocol():
    assert isinstance(SQLiteBackend(), StorageBackend)


def test_postgres_backend_satisfies_protocol():
    """Scaffold still satisfies the Protocol — the methods exist; they
    raise on call. That's the v1.x adopter contract."""
    assert isinstance(PostgresBackend(), StorageBackend)


def test_both_backends_report_their_name():
    assert SQLiteBackend().name == "sqlite"
    assert PostgresBackend().name == "postgres"


# ---------------------------------------------------------------------------
# SQLite backend works end-to-end
# ---------------------------------------------------------------------------


def test_sqlite_backend_connect_open_apply_tx(tmp_path: Path):
    backend = SQLiteBackend()
    cx = backend.connect(path_or_dsn=tmp_path / "v1test.db")
    try:
        backend.apply_schema(cx)
        with backend.tx(cx) as t:
            t.execute(
                "INSERT INTO actors(id, kind, display_name) "
                "VALUES ('human:test', 'human', 'Test User')"
            )
        rows = cx.execute(
            "SELECT id, kind FROM actors WHERE id='human:test'"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["id"] == "human:test"
    finally:
        cx.close()


def test_sqlite_tx_rolls_back_on_exception(tmp_path: Path):
    backend = SQLiteBackend()
    cx = backend.connect(path_or_dsn=tmp_path / "rollback.db")
    try:
        backend.apply_schema(cx)
        with pytest.raises(RuntimeError, match="boom"):
            with backend.tx(cx) as t:
                t.execute(
                    "INSERT INTO actors(id, kind, display_name) "
                    "VALUES ('human:rollback-me', 'human', 'should not exist')"
                )
                raise RuntimeError("boom")
        rows = cx.execute(
            "SELECT * FROM actors WHERE id='human:rollback-me'"
        ).fetchall()
        assert rows == [], "transaction should have rolled back"
    finally:
        cx.close()


# ---------------------------------------------------------------------------
# Postgres backend raises with adopter-friendly errors
# ---------------------------------------------------------------------------


def test_postgres_connect_raises_with_dialect_pointer():
    backend = PostgresBackend(dsn="postgresql://user:pw@localhost/cg")
    with pytest.raises(PostgresBackendNotImplemented) as exc_info:
        backend.connect(path_or_dsn="postgresql://user:pw@localhost/cg")
    msg = str(exc_info.value)
    assert "scaffold" in msg.lower()
    assert "psycopg" in msg.lower() or "dialect" in msg.lower()


def test_postgres_apply_schema_raises_with_translation_pointer():
    backend = PostgresBackend()
    with pytest.raises(PostgresBackendNotImplemented) as exc_info:
        backend.apply_schema(cx=None)
    msg = str(exc_info.value)
    assert "schema.sql" in msg
    assert "trigger" in msg.lower() or "translation" in msg.lower()


def test_postgres_tx_raises():
    backend = PostgresBackend()
    with pytest.raises(PostgresBackendNotImplemented):
        with backend.tx(cx=None):
            pass


# ---------------------------------------------------------------------------
# Registry / factory
# ---------------------------------------------------------------------------


def test_get_backend_defaults_to_sqlite(monkeypatch):
    monkeypatch.delenv("CLOSEGATE_STORAGE_BACKEND", raising=False)
    assert get_backend().name == "sqlite"


def test_get_backend_respects_explicit_name():
    assert get_backend("sqlite").name == "sqlite"
    assert get_backend("postgres").name == "postgres"


def test_get_backend_respects_env_var(monkeypatch):
    monkeypatch.setenv("CLOSEGATE_STORAGE_BACKEND", "postgres")
    assert get_backend().name == "postgres"


def test_get_backend_unknown_name_raises():
    with pytest.raises(KeyError, match="Unknown storage backend"):
        get_backend("cockroach")


def test_register_backend_makes_a_custom_backend_resolvable():
    class _DummyBackend:
        name = "dummy"
        def connect(self, *, path_or_dsn): return None
        def apply_schema(self, cx): return None
        def tx(self, cx):
            from contextlib import contextmanager
            @contextmanager
            def _ctx():
                yield None
            return _ctx()

    dummy = _DummyBackend()
    register_backend("dummy", dummy)
    try:
        assert get_backend("dummy") is dummy
    finally:
        # Clean up registry so the test doesn't leak.
        from closegate_engine.store import backend as _b
        _b._BACKENDS.pop("dummy", None)
