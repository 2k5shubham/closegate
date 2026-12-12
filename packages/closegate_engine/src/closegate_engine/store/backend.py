"""Storage backend abstraction (v1.0 readiness — Phase 1).

closegate's reference engine has been SQLite-only since M0. SQLite is
the right default — single-file deployment, append-only audit triggers,
WAL concurrency that comfortably handles the typical finance-team
write rate. Adopters running shared infrastructure with a Postgres-
only policy need a path to swap storage without rewriting business
logic.

This module defines the v1.0 ``StorageBackend`` Protocol. Two
implementations ship:

- :class:`SQLiteBackend` (default; thin wrapper over the existing
  ``store.db`` module)
- :class:`PostgresBackend` (M5b+ **scaffold**; implements the
  Protocol shape, raises ``NotImplementedError`` on hot paths with
  pointers to the dialect-translation TODOs)

Adopter pattern: subclass ``StorageBackend`` for any backend whose
SQL dialect or transaction model closegate doesn't ship out of the
box (e.g. CockroachDB, DuckDB for analytics offload).

Migration story for v1.x adopters who want to move SQLite → Postgres:

1. Dump the SQLite DB to its canonical schema (``closegate-engine
   audit export``).
2. Stand up a Postgres instance + apply the closegate Postgres
   schema (``closegate-engine schema postgres > schema.sql``;
   shipped as a separate file because dialect translation isn't
   trivial — text vs. timestamp types, trigger syntax, JSONB).
3. Load the SQLite dump into Postgres via your normal ETL.
4. Point ``CLOSEGATE_STORAGE_BACKEND=postgres`` and restart.
5. Run ``closegate-engine audit verify`` to confirm the
   append-only invariants survived the migration.

The dialect-translation work for step 2 is the bulk of what the
:class:`PostgresBackend` scaffold doesn't yet implement.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class StorageBackend(Protocol):
    """The v1.0 storage Protocol every backend implements.

    Stays deliberately small — covers connection lifecycle + transaction
    scope + schema apply. The repos (``store.repos``) call SQL directly
    against the connection object yielded by :meth:`connect`. SQL
    dialect compatibility is the backend implementor's responsibility;
    closegate ships SQLite-dialect SQL in ``schema.sql`` + the repo
    modules.

    Connection objects are duck-typed — implementations may return
    ``sqlite3.Connection``, ``psycopg.Connection``, or any object that
    supports the cursor + execute + commit + rollback shape. The repos
    don't depend on backend-specific types.
    """

    name: str

    def connect(self, *, path_or_dsn: str | Path) -> Any:
        """Open a connection. ``path_or_dsn`` is a filesystem path
        (SQLite) or a DSN URL (Postgres, etc.)."""
        ...

    def apply_schema(self, cx: Any) -> None:
        """Apply the schema idempotently."""
        ...

    def tx(self, cx: Any) -> Iterator[Any]:
        """Transactional scope as a context manager."""
        ...


# ---------------------------------------------------------------------------
# SQLite — the default
# ---------------------------------------------------------------------------


class SQLiteBackend:
    """Default storage backend — thin wrapper over ``store.db``.

    All existing repos work unchanged with this backend; the Protocol
    surface is purely additive.
    """

    name = "sqlite"

    def connect(self, *, path_or_dsn: str | Path):
        from closegate_engine.store import db as dbmod

        return dbmod.connect(Path(path_or_dsn))

    def apply_schema(self, cx) -> None:
        from closegate_engine.store import db as dbmod

        dbmod.apply_schema(cx)

    @contextmanager
    def tx(self, cx) -> Iterator:
        from closegate_engine.store import db as dbmod

        with dbmod.tx(cx) as inner:
            yield inner


# ---------------------------------------------------------------------------
# Postgres — scaffold (v1.x adopter task)
# ---------------------------------------------------------------------------


class PostgresBackendNotImplemented(NotImplementedError):
    """Raised by :class:`PostgresBackend` until adopters wire it.

    Carries pointers to the specific dialect-translation tasks
    closegate hasn't shipped out of the box.
    """


class PostgresBackend:
    """Scaffold — Protocol-conformant; methods raise on real use.

    Wiring (adopter task — bulk is dialect translation):

    1. ``pip install psycopg[binary]`` (or psycopg2-binary for older
       deployments).
    2. Translate ``store/schema.sql`` from SQLite to Postgres dialect:

       - ``TEXT`` → ``TEXT`` (compatible)
       - ``INTEGER PRIMARY KEY`` → ``BIGSERIAL PRIMARY KEY`` or
         ``BIGINT GENERATED ALWAYS AS IDENTITY``
       - ``CHECK(... IN ('...'))`` → ``CHECK(...)`` (compatible) or
         enum types
       - ``DEFAULT (datetime('now'))`` → ``DEFAULT now()``
       - ``CREATE TRIGGER ... BEFORE UPDATE ON audit_events`` —
         translate to Postgres trigger syntax with PL/pgSQL function
       - JSON columns: convert ``TEXT`` (storing JSON) to ``JSONB``
         for index-friendly queries
       - WAL mode → Postgres handles this natively, omit PRAGMA lines

    3. Subclass :class:`PostgresBackend` and override the three
       methods to use ``psycopg.connect`` and ``connection.cursor``
       calls instead of raising.

    4. Run the M0.4 concurrency-atomicity test suite against the
       Postgres backend to confirm the audit-trail invariants hold:

       ``CLOSEGATE_STORAGE_BACKEND=postgres CLOSEGATE_STORAGE_DSN=...
       uv run pytest packages/closegate_policy/tests/``

    Until then, this scaffold is here to pin the Protocol shape and
    document the migration path.
    """

    name = "postgres"

    def __init__(self, *, dsn: str | None = None):
        self.dsn = dsn

    def connect(self, *, path_or_dsn: str | Path):
        raise PostgresBackendNotImplemented(
            "PostgresBackend.connect is a scaffold. Subclass and use "
            "psycopg.connect(dsn) — see the module docstring for the "
            "full dialect-translation walkthrough."
        )

    def apply_schema(self, cx) -> None:
        raise PostgresBackendNotImplemented(
            "PostgresBackend.apply_schema is a scaffold. The Postgres "
            "schema needs hand-translation from store/schema.sql — see "
            "the module docstring for the type + trigger mapping."
        )

    @contextmanager
    def tx(self, cx) -> Iterator:
        raise PostgresBackendNotImplemented(
            "PostgresBackend.tx is a scaffold. Use psycopg's transaction "
            "context manager: `with cx.transaction(): yield cx`."
        )


# ---------------------------------------------------------------------------
# Registry / factory
# ---------------------------------------------------------------------------


_BACKENDS: dict[str, StorageBackend] = {
    "sqlite": SQLiteBackend(),
    "postgres": PostgresBackend(),
}


def register_backend(name: str, backend: StorageBackend) -> None:
    """Register a custom storage backend (e.g. CockroachDB, DuckDB)."""
    _BACKENDS[name] = backend


def get_backend(name: str | None = None) -> StorageBackend:
    """Resolve a backend by name.

    If ``name`` is None, reads ``CLOSEGATE_STORAGE_BACKEND`` from the
    environment, defaulting to ``sqlite``. The default is unchanged
    from the M0 era — adopters opt in to anything else explicitly.
    """
    import os

    resolved = name or os.environ.get("CLOSEGATE_STORAGE_BACKEND", "sqlite")
    if resolved not in _BACKENDS:
        raise KeyError(
            f"Unknown storage backend {resolved!r}. "
            f"Registered: {sorted(_BACKENDS)}. "
            f"Adopters add new backends via register_backend()."
        )
    return _BACKENDS[resolved]
