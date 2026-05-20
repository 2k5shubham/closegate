"""Idempotent seed loader.

Loads gl_entries.json and sl_entries.json into the entries table. Records sha256
of each seed file in a tiny meta table so we can detect drift later.

JSON numbers are parsed via Decimal (json.loads(..., parse_float=Decimal)) so
no float ever exists in the loading pipeline. Amounts are written to SQLite as
canonical Decimal strings (str(Decimal)) — never as REAL.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from closegate_engine.config import EngineSettings


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _amount_str(raw) -> str:
    """Normalize a seed `amount` field to a canonical Decimal string.

    The seed JSON may carry amounts as JSON numbers (legacy) or strings
    (synthetic packs). Either way the value flows through Decimal first so
    no float ever leaks into the DB.
    """
    if isinstance(raw, Decimal):
        return str(raw)
    if isinstance(raw, str):
        return str(Decimal(raw))
    if isinstance(raw, int):
        return str(Decimal(raw))
    if isinstance(raw, float):
        # Defensive: parse_float=Decimal in json.loads should prevent us ever
        # seeing a float here, but if a caller bypasses that, str() the float
        # to avoid IEEE 754 expansion in Decimal(float).
        return str(Decimal(str(raw)))
    raise TypeError(f"Cannot interpret amount of type {type(raw).__name__}: {raw!r}")


def load_entries_into_db(cx: sqlite3.Connection, settings: EngineSettings) -> dict[str, int]:
    """Load GL and SL entries from seed files. Idempotent via INSERT OR IGNORE.

    Returns counts: {"gl": N, "sl": M, "total": N+M}.
    """
    counts = {"gl": 0, "sl": 0}
    for side, path in [("GL", settings.gl_entries_path), ("SL", settings.sl_entries_path)]:
        rows = json.loads(path.read_text(), parse_float=Decimal)
        cur = cx.executemany(
            """
            INSERT OR IGNORE INTO entries(
                entry_id, side, account_code, account_name, amount, currency,
                counterparty, reference, ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    r["entry_id"],
                    side,
                    r["account_code"],
                    r["account_name"],
                    _amount_str(r["amount"]),
                    r["currency"],
                    r.get("counterparty"),
                    r.get("reference"),
                    r["timestamp"],
                )
                for r in rows
            ],
        )
        counts[side.lower()] = cur.rowcount
    counts["total"] = counts["gl"] + counts["sl"]
    return counts


def seed_sha_summary(settings: EngineSettings) -> dict[str, str]:
    return {
        "gl_entries.json": _sha256_of(settings.gl_entries_path),
        "sl_entries.json": _sha256_of(settings.sl_entries_path),
        "matching_spec.json": _sha256_of(settings.matching_spec_path),
        "test_cases.json": _sha256_of(settings.test_cases_path),
    }
