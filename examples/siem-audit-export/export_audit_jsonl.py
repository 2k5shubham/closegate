"""Export closegate's audit log as JSON Lines for SIEM ingestion.

Reads ``audit_events`` from a closegate SQLite database (read-only) and
writes one JSON object per line, shaped after the Elastic Common Schema
(ECS) so Elastic, Splunk (``_json`` sourcetype / HEC), Datadog Logs and
similar tools can index it without a custom parser.

What "ECS-flavoured" means here, honestly:

* ``@timestamp``, ``event.*``, ``user.id``, ``observer.*`` and ``ecs.version``
  use ECS field names and allowed values (``event.kind``, ``event.category``,
  ``event.type``, ``event.outcome``).
* Everything closegate-specific (match/entry ids, state transition, policy
  clause, raw payload) lives under a custom ``closegate.*`` namespace, as
  ECS recommends for vendor fields.
* It has not been validated against an official ECS or OCSF schema tool
  and is not an OCSF class mapping.

The export is incremental: ``--after-id`` skips rows already shipped
(``event.sequence`` is the audit row id, which is monotonic because the
table is append-only), and the last exported id is printed to stderr so a
cron job or log forwarder can persist its cursor.

Usage::

    python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db > audit.jsonl
    python examples/siem-audit-export/export_audit_jsonl.py --db data/recon.db \\
        --after-id 1200 --out /var/log/closegate/audit.jsonl

Standard library only; runs under any Python 3.12+.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

ECS_VERSION = "8.11.0"
DATASET = "closegate.audit"

# Audit event types that record the gate refusing an action outright.
DENIED_EVENTS = {"POLICY_VIOLATION"}
# The gate routed the action to a human instead of executing it.
HELD_EVENTS = {"APPROVAL_REQUIRED"}
# Events that changed reconciliation state.
CHANGE_EVENTS = {
    "MATCH_PROPOSED",
    "MATCH_CONFIRMED",
    "MATCH_REJECTED",
    "ENTRY_FLAGGED",
    "MATCH_ESCALATED",
    "ESCALATION_RESOLVED",
}


def _timestamp(raw: str) -> str:
    """SQLite stores UTC as 'YYYY-MM-DD HH:MM:SS'; emit RFC 3339 with Z."""
    ts = datetime.fromisoformat(raw)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _actor_kind(actor_id: str) -> str:
    prefix = actor_id.split(":", 1)[0]
    return prefix if prefix in {"human", "llm", "engine"} else "unknown"


def to_ecs(row: sqlite3.Row) -> dict[str, Any]:
    """Map one audit_events row to an ECS-flavoured document."""
    event_type = row["event_type"]
    payload = json.loads(row["payload_json"]) if row["payload_json"] else None

    if event_type in DENIED_EVENTS:
        ecs_type, outcome = ["denied"], "failure"
    elif event_type == "OUTBOX_DEAD_LETTER":  # a side-effect was never delivered
        ecs_type, outcome = ["error"], "failure"
    elif event_type in HELD_EVENTS:
        ecs_type, outcome = ["denied"], "unknown"  # held for a human, not failed
    elif event_type in CHANGE_EVENTS:
        ecs_type, outcome = ["change"], "success"
    else:
        ecs_type, outcome = ["info"], "unknown"

    doc: dict[str, Any] = {
        "@timestamp": _timestamp(row["ts"]),
        "ecs": {"version": ECS_VERSION},
        "event": {
            "id": f"closegate-audit-{row['id']}",
            "sequence": row["id"],
            "kind": "event",
            "category": ["database"],
            "type": ecs_type,
            "action": event_type,
            "outcome": outcome,
            "dataset": DATASET,
            "module": "closegate",
        },
        "observer": {"vendor": "closegate", "product": "closegate-engine", "type": "policy-gate"},
        "user": {"id": row["actor_id"]},
        "closegate": {
            "actor": {"kind": _actor_kind(row["actor_id"])},
            "event_type": event_type,
        },
    }
    if row["rationale"]:
        doc["event"]["reason"] = row["rationale"]

    cg = doc["closegate"]
    for col in ("match_id", "entry_id", "session_id", "before_state", "after_state"):
        if row[col] is not None:
            cg[col] = row[col]
    if isinstance(payload, dict) and "rule_text" in payload:
        cg["policy"] = {
            k: payload[k] for k in ("reason", "rule_text", "rule_source") if k in payload
        }
        doc["rule"] = {
            "name": payload.get("reason"),
            "reference": payload.get("rule_source"),
            "description": payload.get("rule_text"),
        }
    if payload is not None:
        cg["payload"] = payload
    return doc


def iter_events(db_path: Path, after_id: int = 0, limit: int | None = None) -> Iterator[dict]:
    """Yield ECS docs for audit rows with id > after_id, oldest first."""
    cx = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cx.row_factory = sqlite3.Row
    try:
        sql = "SELECT * FROM audit_events WHERE id > ? ORDER BY id"
        params: list[Any] = [after_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        for row in cx.execute(sql, params):
            yield to_ecs(row)
    finally:
        cx.close()


def export(db_path: Path, out: TextIO, after_id: int = 0, limit: int | None = None) -> int:
    """Write JSON Lines to `out`; return the last exported id (or after_id)."""
    last = after_id
    for doc in iter_events(db_path, after_id, limit):
        out.write(json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n")
        last = doc["event"]["sequence"]
    return last


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", type=Path, required=True, help="closegate SQLite DB (recon.db)")
    ap.add_argument(
        "--after-id",
        type=int,
        default=0,
        help="export only rows with id greater than this (cursor)",
    )
    ap.add_argument("--limit", type=int, default=None, help="max rows to export")
    ap.add_argument("--out", type=Path, default=None, help="append to this file (default stdout)")
    args = ap.parse_args(argv)

    if not args.db.exists():
        ap.error(f"database not found: {args.db}")
    if args.out:
        with args.out.open("a", encoding="utf-8") as fh:
            last = export(args.db, fh, args.after_id, args.limit)
    else:
        last = export(args.db, sys.stdout, args.after_id, args.limit)
    print(f"last_exported_id={last}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
