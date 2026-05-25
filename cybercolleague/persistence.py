"""Simple SQLite persistence for meeting state."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from cybercolleague.config import get_settings


def _get_db_path() -> Path:
    settings = get_settings()
    data_dir = Path(settings.chroma_db_path).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "meetings.db"


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(_get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize the meetings table."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                platform TEXT NOT NULL,
                meeting_url TEXT NOT NULL,
                title TEXT NOT NULL,
                started_at TEXT,
                ended_at TEXT,
                participants TEXT,
                transcript TEXT,
                decisions TEXT,
                action_items TEXT,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def save_meeting(meeting: dict[str, Any]) -> None:
    """Save or update a meeting record."""
    init_db()
    with _get_connection() as conn:
        conn.execute(
            """
            INSERT INTO meetings (id, status, platform, meeting_url, title,
                                  started_at, ended_at, participants,
                                  transcript, decisions, action_items)
            VALUES (:id, :status, :platform, :meeting_url, :title,
                    :started_at, :ended_at, :participants,
                    :transcript, :decisions, :action_items)
            ON CONFLICT(id) DO UPDATE SET
                status=excluded.status,
                started_at=excluded.started_at,
                ended_at=excluded.ended_at,
                participants=excluded.participants,
                transcript=excluded.transcript,
                decisions=excluded.decisions,
                action_items=excluded.action_items,
                updated_at=CURRENT_TIMESTAMP
            """,
            {
                "id": meeting["id"],
                "status": meeting["status"],
                "platform": meeting["platform"],
                "meeting_url": meeting.get("meeting_url", ""),
                "title": meeting["title"],
                "started_at": meeting.get("started_at"),
                "ended_at": meeting.get("ended_at"),
                "participants": json.dumps(meeting.get("participants", {}), ensure_ascii=False),
                "transcript": json.dumps(meeting.get("transcript", []), ensure_ascii=False),
                "decisions": json.dumps(meeting.get("decisions", []), ensure_ascii=False),
                "action_items": json.dumps(meeting.get("action_items", []), ensure_ascii=False),
            },
        )
        conn.commit()


def load_active_meetings() -> list[dict[str, Any]]:
    """Load meetings that are not ended."""
    init_db()
    with _get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM meetings WHERE status != 'ENDED'"
        ).fetchall()
    return [_deserialize(dict(row)) for row in rows]


def delete_meeting(meeting_id: str) -> None:
    """Remove a meeting record."""
    init_db()
    with _get_connection() as conn:
        conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
        conn.commit()


def _deserialize(row: dict[str, Any]) -> dict[str, Any]:
    """Deserialize JSON columns."""
    for key in ("participants", "transcript", "decisions", "action_items"):
        if row.get(key):
            row[key] = json.loads(row[key])
    return row
