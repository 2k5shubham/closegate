"""SQLite connection factory + schema bootstrap."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection with sane defaults. Creates parent dir if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(
        db_path,
        detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        isolation_level=None,  # we manage transactions explicitly
    )
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys=ON;")
    cx.execute("PRAGMA journal_mode=WAL;")
    cx.execute("PRAGMA synchronous=NORMAL;")
    return cx


def apply_schema(cx: sqlite3.Connection) -> None:
    """Apply schema.sql idempotently."""
    cx.executescript(SCHEMA_FILE.read_text())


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
