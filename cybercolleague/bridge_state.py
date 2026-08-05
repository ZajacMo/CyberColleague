"""Durable per-session state for the desktop JSON bridge."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import suppress
from pathlib import Path
from typing import Any

from cybercolleague.agent import ChatMessage
from cybercolleague.workflow import (
    InformationChecklist,
    build_workflow_snapshot,
    restore_workflow_session,
)

STATE_VERSION = 1
MAX_SAVED_SESSIONS = 128
MAX_HISTORY_MESSAGES = 100


class BridgeStateStore:
    """Atomically save and restore one LiveSession per desktop session key."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def restore(self, session_key: str, live: Any) -> bool:
        """Restore state into an existing LiveSession runtime when available."""
        path = self._path(session_key)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
                return False
            live.session = restore_workflow_session(data["workflow"])
            checklist = data.get("checklist")
            live.checklist = (
                InformationChecklist.from_dict(checklist) if isinstance(checklist, dict) else None
            )
            live.history = [
                ChatMessage(role=str(item["role"]), content=str(item["content"]))
                for item in data.get("history", [])
                if isinstance(item, dict) and item.get("role") and item.get("content")
            ]
            live._deep_questions = [
                str(question)
                for question in data.get("deep_questions", [])
                if str(question).strip()
            ]
            live._last_attached_capture_id = data.get("last_attached_capture_id") or None
            live.intake_queue = None
            live.deep_reader = None
            if live.scheduler is not None:
                live.scheduler.ingestor.session = live.session
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            return False
        return True

    def save(self, session_key: str, live: Any) -> Path:
        """Write current state atomically and prune old desktop sessions."""
        self._prepare_root()
        path = self._path(session_key)
        temporary = path.with_suffix(f".{os.getpid()}.tmp")
        payload = {
            "version": STATE_VERSION,
            "workflow": build_workflow_snapshot(live.session).to_dict(),
            "checklist": live.checklist.to_dict() if live.checklist is not None else None,
            "history": [
                {"role": message.role, "content": message.content}
                for message in live.history[-MAX_HISTORY_MESSAGES:]
            ],
            "deep_questions": list(live.deep_questions()),
            "last_attached_capture_id": live._last_attached_capture_id,
        }
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temporary.chmod(0o600)
        temporary.replace(path)
        self._prune()
        return path

    def _path(self, session_key: str) -> Path:
        digest = hashlib.sha256(session_key.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def _prepare_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            self.root.chmod(0o700)

    def _prune(self) -> None:
        paths = sorted(
            self.root.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        for stale in paths[MAX_SAVED_SESSIONS:]:
            try:
                stale.unlink()
            except OSError:
                continue
