"""agent.db repositories.

Four tables: sessions, chat_messages, agent_traces, pending_approvals.
The agent service owns this DB; nothing in the engine reaches it.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any


class SessionRepo:
    @staticmethod
    def create(
        cx: sqlite3.Connection,
        session_id: str,
        human_actor_id: str,
        llm_actor_id: str,
        model: str,
    ) -> None:
        cx.execute(
            "INSERT INTO sessions(id, human_actor_id, llm_actor_id, model) VALUES (?, ?, ?, ?)",
            (session_id, human_actor_id, llm_actor_id, model),
        )

    @staticmethod
    def get(cx: sqlite3.Connection, session_id: str) -> dict[str, Any] | None:
        row = cx.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_all(cx: sqlite3.Connection) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in cx.execute("SELECT * FROM sessions ORDER BY created_at DESC").fetchall()
        ]


class ChatRepo:
    @staticmethod
    def append(
        cx: sqlite3.Connection,
        session_id: str,
        role: str,
        content: dict | list | str,
    ) -> int:
        cur = cx.execute(
            "INSERT INTO chat_messages(session_id, role, content_json) VALUES (?, ?, ?)",
            (session_id, role, json.dumps(content)),
        )
        return cur.lastrowid

    @staticmethod
    def for_session(cx: sqlite3.Connection, session_id: str) -> list[dict[str, Any]]:
        rows = cx.execute(
            "SELECT * FROM chat_messages WHERE session_id=? ORDER BY id", (session_id,)
        ).fetchall()
        return [{**dict(r), "content": json.loads(r["content_json"])} for r in rows]


class TraceRepo:
    @staticmethod
    def record(
        cx: sqlite3.Connection,
        session_id: str,
        turn_number: int,
        kind: str,
        latency_ms: float,
        tool_name: str | None = None,
        cache_read_tokens: int | None = None,
        cache_creation_tokens: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> int:
        cur = cx.execute(
            """
            INSERT INTO agent_traces(
                session_id, turn_number, kind, tool_name, latency_ms,
                cache_read_tokens, cache_creation_tokens, input_tokens, output_tokens
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                turn_number,
                kind,
                tool_name,
                latency_ms,
                cache_read_tokens,
                cache_creation_tokens,
                input_tokens,
                output_tokens,
            ),
        )
        return cur.lastrowid

    @staticmethod
    def for_session(cx: sqlite3.Connection, session_id: str) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in cx.execute(
                "SELECT * FROM agent_traces WHERE session_id=? ORDER BY id", (session_id,)
            ).fetchall()
        ]

    @staticmethod
    def latency_summary(cx: sqlite3.Connection) -> list[dict[str, Any]]:
        """Per-kind p50/p95 across all sessions."""
        rows = cx.execute("""
            SELECT kind, tool_name,
                   COUNT(*) as n,
                   AVG(latency_ms) as mean,
                   MIN(latency_ms) as min,
                   MAX(latency_ms) as max
            FROM agent_traces
            GROUP BY kind, tool_name
            ORDER BY kind, tool_name
        """).fetchall()
        return [dict(r) for r in rows]


class PendingApprovalRepo:
    @staticmethod
    def create(
        cx: sqlite3.Connection,
        approval_id: str,
        session_id: str,
        match_id: str,
        reason: str,
        envelope: dict,
    ) -> None:
        cx.execute(
            """
            INSERT INTO pending_approvals(id, session_id, match_id, reason, envelope_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (approval_id, session_id, match_id, reason, json.dumps(envelope)),
        )

    @staticmethod
    def list_pending(
        cx: sqlite3.Connection,
        session_id: str | None = None,
        human_actor_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Pending approvals, optionally for one session and/or one session owner."""
        sql = "SELECT * FROM pending_approvals WHERE state='PENDING'"
        params: tuple[str, ...] = ()
        if session_id:
            sql += " AND session_id=?"
            params += (session_id,)
        if human_actor_id:
            sql += " AND session_id IN (SELECT id FROM sessions WHERE human_actor_id=?)"
            params += (human_actor_id,)
        sql += " ORDER BY created_at DESC"
        rows = cx.execute(sql, params).fetchall()
        return [{**dict(r), "envelope": json.loads(r["envelope_json"])} for r in rows]

    @staticmethod
    def get_by_match(
        cx: sqlite3.Connection, match_id: str, session_id: str | None = None
    ) -> dict[str, Any] | None:
        sql = "SELECT * FROM pending_approvals WHERE match_id=? AND state='PENDING'"
        params: tuple = (match_id,)
        if session_id:
            sql += " AND session_id=?"
            params = (match_id, session_id)
        sql += " ORDER BY created_at DESC, id DESC LIMIT 1"
        row = cx.execute(sql, params).fetchone()
        if not row:
            return None
        return {**dict(row), "envelope": json.loads(row["envelope_json"])}

    @staticmethod
    def resolve(
        cx: sqlite3.Connection,
        approval_id: str,
        action: str,  # 'approved' | 'rejected'
        rationale: str,
    ) -> None:
        cx.execute(
            """
            UPDATE pending_approvals
            SET state='RESOLVED', resolved_action=?, rationale=?, resolved_at=datetime('now')
            WHERE id=?
            """,
            (action, rationale, approval_id),
        )
