"""SQLite connection factory + schema bootstrap."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from closegate_engine.store.audit_chain import migrate_audit_chain

SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def connect(db_path: Path, *, check_same_thread: bool = True) -> sqlite3.Connection:
    """Open a connection with sane defaults. Creates parent dir if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(
        db_path,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        isolation_level=None,  # we manage transactions explicitly
        check_same_thread=check_same_thread,
    )
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys=ON;")
    cx.execute("PRAGMA journal_mode=WAL;")
    cx.execute("PRAGMA synchronous=NORMAL;")
    return cx


def apply_schema(cx: sqlite3.Connection) -> None:
    """Apply schema.sql idempotently, then upgrade tables created by older releases."""
    cx.executescript(SCHEMA_FILE.read_text())
    migrate_actor_status(cx)
    migrate_actor_service_kind(cx)
    migrate_toolgate_approvals(cx)
    migrate_audit_chain(cx)


#: Columns added to ``actors`` for the operator kill switch (#81). ``CREATE TABLE
#: IF NOT EXISTS`` leaves an existing table alone, so a database created before
#: #81 gets them from :func:`migrate_actor_status`. Keep in step with schema.sql.
_ACTOR_STATUS_COLUMNS: tuple[tuple[str, str], ...] = (
    (
        "status",
        "TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','suspended'))",
    ),
    ("suspended_by", "TEXT"),
    ("suspended_at", "TEXT"),
    ("suspension_reason", "TEXT"),
)


def migrate_actor_status(cx: sqlite3.Connection) -> None:
    """Add the #81 status columns to an ``actors`` table that predates them.

    Idempotent and cheap (one ``PRAGMA table_info``), so the write path calls
    it too: a server started on an old database without ``apply_schema`` still
    gets the columns before its first gated write. Existing actors become
    ``active``. Does nothing when the table does not exist yet.
    """
    have = {row[1] for row in cx.execute("PRAGMA table_info(actors)").fetchall()}
    if not have:
        return
    for name, decl in _ACTOR_STATUS_COLUMNS:
        if name not in have:
            try:
                cx.execute(f"ALTER TABLE actors ADD COLUMN {name} {decl}")
            except sqlite3.OperationalError as exc:
                # Another connection added it between our PRAGMA and ALTER.
                if "duplicate column" not in str(exc):
                    raise


#: Columns of ``actors`` after ``service`` actors (#155). Keep in step with
#: schema.sql; :func:`migrate_actor_service_kind` rebuilds a table whose kind
#: CHECK predates them, because SQLite cannot widen a CHECK.
_ACTOR_COLUMNS: tuple[str, ...] = (
    "id",
    "kind",
    "display_name",
    "created_at",
    "status",
    "suspended_by",
    "suspended_at",
    "suspension_reason",
)


def migrate_actor_service_kind(cx: sqlite3.Connection) -> None:
    """Rebuild a pre-#155 ``actors`` table so it can hold ``service`` actors.

    Idempotent: a table whose kind CHECK already names ``service``, and a
    missing table, are left alone. ``actors`` is referenced by foreign keys
    from ``matches`` and ``audit_events``, so the rebuild follows SQLite's
    table-rebuild procedure: foreign keys off (outside the transaction, where
    the pragma takes effect), copy every row in one transaction, verify with
    ``foreign_key_check``, then foreign keys back on. Callers must not hold
    an open transaction; ``apply_schema`` never does.
    """
    row = cx.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='actors'"
    ).fetchone()
    if row is None or "'service'" in (row[0] or ""):
        return
    have = {r[1] for r in cx.execute("PRAGMA table_info(actors)").fetchall()}
    common = [c for c in _ACTOR_COLUMNS if c in have]
    cols = ", ".join(common)
    cx.execute("PRAGMA foreign_keys=OFF")
    try:
        cx.execute("BEGIN IMMEDIATE")
        try:
            # Re-check inside the write transaction: another connection may
            # have rebuilt the table between the check above and BEGIN.
            row = cx.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='actors'"
            ).fetchone()
            if row is not None and "'service'" in (row[0] or ""):
                cx.execute("COMMIT")
                return
            cx.execute(
                "CREATE TABLE actors_new ("
                "  id TEXT PRIMARY KEY,"
                "  kind TEXT NOT NULL CHECK(kind IN ('human','engine','llm','service')),"
                "  display_name TEXT NOT NULL,"
                "  created_at TEXT NOT NULL DEFAULT (datetime('now')),"
                "  status TEXT NOT NULL DEFAULT 'active'"
                "    CHECK(status IN ('active','suspended')),"
                "  suspended_by TEXT,"
                "  suspended_at TEXT,"
                "  suspension_reason TEXT"
                ")"
            )
            cx.execute(f"INSERT INTO actors_new({cols}) SELECT {cols} FROM actors")
            cx.execute("DROP TABLE actors")
            cx.execute("ALTER TABLE actors_new RENAME TO actors")
            violations = cx.execute("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise sqlite3.IntegrityError(
                    f"actors rebuild left {len(violations)} foreign key violation(s)"
                )
            cx.execute("COMMIT")
        except Exception:
            cx.execute("ROLLBACK")
            raise
    finally:
        cx.execute("PRAGMA foreign_keys=ON")


#: Columns of ``toolgate_approvals`` after the rejection state (#93). Keep in
#: step with schema.sql; :func:`migrate_toolgate_approvals` rebuilds a table
#: created before ``REJECTED`` existed, because SQLite cannot widen a CHECK.
_TOOLGATE_APPROVAL_COLUMNS: tuple[str, ...] = (
    "request_id",
    "approval_key",
    "request_audit_id",
    "approval_audit_id",
    "requested_by",
    "approved_by",
    "expires_at",
    "consumed_audit_id",
    "rejection_audit_id",
    "rejected_by",
    "status",
)


def migrate_toolgate_approvals(cx: sqlite3.Connection) -> None:
    """Rebuild a pre-#93 ``toolgate_approvals`` so it can hold ``REJECTED`` rows.

    Idempotent: a table that already has the rejection columns and a CHECK
    naming ``REJECTED`` is left alone, as is a missing table. The rebuild
    copies every existing row in one transaction and recreates the indexes
    that dropping the old table removes.
    """
    row = cx.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='toolgate_approvals'"
    ).fetchone()
    if row is None:
        return
    have = {r[1] for r in cx.execute("PRAGMA table_info(toolgate_approvals)").fetchall()}
    if {"rejection_audit_id", "rejected_by"} <= have and "'REJECTED'" in (row[0] or ""):
        return
    cx.execute("BEGIN IMMEDIATE")
    try:
        # Re-check inside the write transaction: another connection may have
        # rebuilt the table between the check above and BEGIN IMMEDIATE.
        have = {r[1] for r in cx.execute("PRAGMA table_info(toolgate_approvals)").fetchall()}
        row = cx.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='toolgate_approvals'"
        ).fetchone()
        if {"rejection_audit_id", "rejected_by"} <= have and "'REJECTED'" in (row[0] or ""):
            cx.execute("COMMIT")
            return
        common = [c for c in _TOOLGATE_APPROVAL_COLUMNS if c in have]
        cols = ", ".join(common)
        cx.execute(
            "CREATE TABLE toolgate_approvals_new ("
            "  request_id TEXT PRIMARY KEY,"
            "  approval_key TEXT NOT NULL,"
            "  request_audit_id INTEGER NOT NULL REFERENCES audit_events(id),"
            "  approval_audit_id INTEGER REFERENCES audit_events(id),"
            "  requested_by TEXT NOT NULL,"
            "  approved_by TEXT,"
            "  expires_at TEXT,"
            "  consumed_audit_id INTEGER REFERENCES audit_events(id),"
            "  rejection_audit_id INTEGER REFERENCES audit_events(id),"
            "  rejected_by TEXT,"
            "  status TEXT NOT NULL"
            "    CHECK(status IN ('PENDING', 'APPROVED', 'CONSUMED', 'REJECTED'))"
            ")"
        )
        cx.execute(
            f"INSERT INTO toolgate_approvals_new({cols}) SELECT {cols} FROM toolgate_approvals"
        )
        cx.execute("DROP TABLE toolgate_approvals")
        cx.execute("ALTER TABLE toolgate_approvals_new RENAME TO toolgate_approvals")
        cx.execute(
            "CREATE INDEX IF NOT EXISTS idx_toolgate_approvals_key_status"
            " ON toolgate_approvals(approval_key, status)"
        )
        cx.execute(
            "CREATE INDEX IF NOT EXISTS idx_toolgate_approvals_status ON toolgate_approvals(status)"
        )
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise


@contextmanager
def tx(cx: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Transactional scope using BEGIN IMMEDIATE for write coordination.

    SoD enforcement, audit writes, and state transitions all go through this so
    that a crash mid-operation leaves the DB consistent.
    """
    cx.execute("BEGIN IMMEDIATE")
    try:
        yield cx
        cx.execute("COMMIT")
    except Exception:
        cx.execute("ROLLBACK")
        raise
