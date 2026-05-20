"""Advisory single-writer locks.

When a workflow needs to ensure no parallel run on the same logical key
(workflow, period, entity), wrap it in :func:`advisory`. The lock is
backed by a row in the engine's `advisory_locks` table — race-free under
SQLite WAL mode via INSERT-and-check-rowcount.

> **M0.4 status.** This module is the public surface for adopters who
> need single-writer semantics. The engine's existing reconciliation
> path does not yet acquire locks (the demo is single-process); workflow
> packages added in M3 will use it.

Use cases:

- Running a workflow that must not have a parallel run on the same
  ``(workflow, period, entity)``
- Importing a batch where partial concurrent imports would corrupt state
- Hot-reloading ``policy.yaml`` so no two workflows mid-flight read
  different policies

Usage::

    import sqlite3
    from closegate_policy.locks import advisory, LockHeld

    cx = sqlite3.connect("data/recon.db")
    try:
        with advisory(cx, key="reconciliation:2026-04:us-parent",
                      holder_id="engine:v1"):
            run_my_workflow()
    except LockHeld as exc:
        print(f"Skipping — already running: {exc}")
"""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator

from closegate_policy.clock import gate_now_utc


class LockHeld(Exception):
    """Raised when an advisory lock is already held by another holder."""

    def __init__(self, key: str, holder_id: str | None = None):
        self.key = key
        self.holder_id = holder_id
        msg = f"advisory lock {key!r} is held"
        if holder_id:
            msg += f" by {holder_id!r}"
        super().__init__(msg)


def acquire(
    cx: sqlite3.Connection,
    key: str,
    *,
    holder_id: str | None = None,
) -> bool:
    """Try to acquire `key` — non-blocking. Returns True on success.

    Returns False if the lock is already held; the caller decides whether
    to wait, retry, or skip.
    """
    cur = cx.execute(
        "INSERT OR IGNORE INTO advisory_locks(key, acquired_at_utc, holder_id) "
        "VALUES (?, ?, ?)",
        (key, gate_now_utc().isoformat(), holder_id),
    )
    return cur.rowcount > 0


def release(cx: sqlite3.Connection, key: str) -> bool:
    """Release `key`. Returns True if the lock was held + released."""
    cur = cx.execute(
        "DELETE FROM advisory_locks WHERE key = ?",
        (key,),
    )
    return cur.rowcount > 0


def lookup_holder(cx: sqlite3.Connection, key: str) -> str | None:
    """Return the holder_id of `key` if held, else None."""
    row = cx.execute(
        "SELECT holder_id FROM advisory_locks WHERE key = ?",
        (key,),
    ).fetchone()
    if row is None:
        return None
    return row[0]


@contextlib.contextmanager
def advisory(
    cx: sqlite3.Connection,
    key: str,
    *,
    holder_id: str | None = None,
) -> Iterator[None]:
    """Acquire an advisory lock for the duration of the with-block.

    Raises :class:`LockHeld` immediately (no wait) if the key is already
    held. Releases the lock on context exit (success or exception).

    `holder_id` is recorded in the lock row so other observers can see
    which actor or process is holding the lock — useful when the LockHeld
    error message needs to identify the holder.
    """
    if not acquire(cx, key, holder_id=holder_id):
        existing = lookup_holder(cx, key)
        raise LockHeld(key, holder_id=existing)
    try:
        yield
    finally:
        release(cx, key)
