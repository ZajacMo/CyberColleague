"""File-backed typed stores for consolidated memory.

Adapted from UnifyAI's KnowledgeManager, ContactManager, and TaskScheduler
patterns: structured claims with provenance, lifecycle management, and
federated search across contexts — but backed by local JSONL files instead
of Postgres, so the runtime has zero external database dependencies.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _data_dir() -> Path:
    env = os.environ.get("CYBERCOLLEAGUE_DATA_DIR", "")
    if env:
        return Path(env) / "memory"
    return Path("data/memory")


# ── Knowledge ────────────────────────────────────────────────────────


@dataclass
class KnowledgeEntry:
    """A durable, sourced claim stored in the knowledge ledger."""

    knowledge_id: str
    title: str
    content: str
    kind: str = "fact"  # fact | decision | lesson | preference | rule
    topics: list[str] = field(default_factory=list)
    confidence: float = 1.0
    source_refs: list[str] = field(default_factory=list)
    status: str = "active"  # active | superseded | invalidated
    supersedes_ids: list[str] = field(default_factory=list)
    superseded_by_id: str = ""
    observed_at: str = field(default_factory=_now)
    valid_until: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "knowledge_id": self.knowledge_id,
            "title": self.title,
            "content": self.content,
            "kind": self.kind,
            "topics": self.topics,
            "confidence": self.confidence,
            "source_refs": self.source_refs,
            "status": self.status,
            "supersedes_ids": self.supersedes_ids,
            "superseded_by_id": self.superseded_by_id,
            "observed_at": self.observed_at,
            "valid_until": self.valid_until,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KnowledgeEntry:
        return cls(
            knowledge_id=data.get("knowledge_id", ""),
            title=data.get("title", ""),
            content=data.get("content", ""),
            kind=data.get("kind", "fact"),
            topics=data.get("topics", []),
            confidence=data.get("confidence", 1.0),
            source_refs=data.get("source_refs", []),
            status=data.get("status", "active"),
            supersedes_ids=data.get("supersedes_ids", []),
            superseded_by_id=data.get("superseded_by_id", ""),
            observed_at=data.get("observed_at", ""),
            valid_until=data.get("valid_until", ""),
        )


class KnowledgeStore:
    """JSONL-backed knowledge ledger with lifecycle management.

    Pattern transferred from UnifyAI KnowledgeManager:
    - Soft invalidation (never truly delete)
    - Supersede chain for corrections
    - Source provenance tracking
    - Federated search across topic prefixes
    """

    _instances: ClassVar[dict[str, KnowledgeStore]] = {}

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else _data_dir() / "knowledge.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def for_task(cls, task_id: str) -> KnowledgeStore:
        if task_id not in cls._instances:
            cls._instances[task_id] = cls(_data_dir() / task_id / "knowledge.jsonl")
        return cls._instances[task_id]

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return rows

    def _append(self, entry: KnowledgeEntry) -> None:
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")

    def _rewrite(self, entries: list[KnowledgeEntry]) -> None:
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for entry in entries:
                fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        tmp.replace(self.path)

    def add(
        self,
        title: str,
        content: str,
        *,
        kind: str = "fact",
        topics: list[str] | None = None,
        confidence: float = 1.0,
        source_refs: list[str] | None = None,
    ) -> KnowledgeEntry:
        entry = KnowledgeEntry(
            knowledge_id=uuid.uuid4().hex[:12],
            title=title,
            content=content,
            kind=kind,
            topics=topics or [],
            confidence=confidence,
            source_refs=source_refs or [],
        )
        self._append(entry)
        return entry

    def update(self, knowledge_id: str, **fields: Any) -> KnowledgeEntry | None:
        entries = [KnowledgeEntry.from_dict(r) for r in self._read_all()]
        for i, entry in enumerate(entries):
            if entry.knowledge_id == knowledge_id and entry.status == "active":
                for key, value in fields.items():
                    if hasattr(entry, key):
                        setattr(entry, key, value)
                self._rewrite(entries)
                return entry
        return None

    def supersede(self, old_id: str, new_title: str, new_content: str) -> KnowledgeEntry | None:
        old = self.get(old_id)
        if old is None:
            return None
        new_entry = self.add(
            title=new_title,
            content=new_content,
            kind=old.kind,
            topics=list(old.topics),
            confidence=old.confidence,
            source_refs=list(old.source_refs),
        )
        new_entry.supersedes_ids = [old_id]
        self.update(old_id, status="superseded", superseded_by_id=new_entry.knowledge_id)
        self._append(new_entry)  # re-append with updated supersedes_ids
        return new_entry

    def invalidate(self, knowledge_id: str) -> KnowledgeEntry | None:
        return self.update(knowledge_id, status="invalidated")

    def get(self, knowledge_id: str) -> KnowledgeEntry | None:
        for row in self._read_all():
            if row.get("knowledge_id") == knowledge_id:
                return KnowledgeEntry.from_dict(row)
        return None

    def search(self, query: str, *, limit: int = 10) -> list[KnowledgeEntry]:
        query_lower = query.lower()
        results: list[KnowledgeEntry] = []
        for row in self._read_all():
            if row.get("status") != "active":
                continue
            entry = KnowledgeEntry.from_dict(row)
            if (
                query_lower in entry.title.lower()
                or query_lower in entry.content.lower()
                or any(query_lower in t.lower() for t in entry.topics)
            ):
                results.append(entry)
        return results[:limit]

    def list_active(self) -> list[KnowledgeEntry]:
        return [
            KnowledgeEntry.from_dict(r)
            for r in self._read_all()
            if r.get("status") == "active"
        ]

    def list_by_topic(self, topic: str) -> list[KnowledgeEntry]:
        topic_lower = topic.lower()
        return [
            KnowledgeEntry.from_dict(r)
            for r in self._read_all()
            if r.get("status") == "active"
            and any(topic_lower in t.lower() for t in r.get("topics", []))
        ]

    def as_text(self) -> str:
        """Render active knowledge as a compact text block for LLM context."""
        entries = self.list_active()
        if not entries:
            return ""
        lines = ["## 持久知识 (Knowledge Store)"]
        for e in entries:
            lines.append(f"- [{e.kind}] {e.title}: {e.content[:200]}")
        return "\n".join(lines)


# ── Contacts ──────────────────────────────────────────────────────────


@dataclass
class ContactEntry:
    """A person or entity profile extracted from conversations."""

    contact_id: str
    name: str
    role: str = ""
    preferences: list[str] = field(default_factory=list)
    notes: str = ""
    observed_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contact_id": self.contact_id,
            "name": self.name,
            "role": self.role,
            "preferences": self.preferences,
            "notes": self.notes,
            "observed_at": self.observed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContactEntry:
        return cls(
            contact_id=data.get("contact_id", ""),
            name=data.get("name", ""),
            role=data.get("role", ""),
            preferences=data.get("preferences", []),
            notes=data.get("notes", ""),
            observed_at=data.get("observed_at", ""),
        )


class ContactStore:
    """JSONL-backed contact profiles extracted from conversations."""

    _instances: ClassVar[dict[str, ContactStore]] = {}

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else _data_dir() / "contacts.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def for_task(cls, task_id: str) -> ContactStore:
        if task_id not in cls._instances:
            cls._instances[task_id] = cls(_data_dir() / task_id / "contacts.jsonl")
        return cls._instances[task_id]

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return rows

    def _rewrite(self, entries: list[ContactEntry]) -> None:
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for entry in entries:
                fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        tmp.replace(self.path)

    def upsert(self, name: str, **fields: Any) -> ContactEntry:
        rows = self._read_all()
        for row in rows:
            if row.get("name") == name:
                entry = ContactEntry.from_dict(row)
                for key, value in fields.items():
                    if hasattr(entry, key):
                        setattr(entry, key, value)
                self._rewrite(
                    [
                        ContactEntry.from_dict(r) if r.get("name") != name else entry
                        for r in rows
                    ]
                )
                return entry
        entry = ContactEntry(contact_id=uuid.uuid4().hex[:12], name=name, **fields)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        return entry

    def list_all(self) -> list[ContactEntry]:
        return [ContactEntry.from_dict(r) for r in self._read_all()]

    def as_text(self) -> str:
        entries = self.list_all()
        if not entries:
            return ""
        lines = ["## 联系人 (Contact Store)"]
        for e in entries:
            prefs = f" 偏好: {', '.join(e.preferences)}" if e.preferences else ""
            lines.append(f"- {e.name} ({e.role}){prefs}")
        return "\n".join(lines)


# ── Tasks ─────────────────────────────────────────────────────────────


@dataclass
class TaskEntry:
    """A remembered task commitment extracted from conversations."""

    task_id: str
    description: str
    status: str = "pending"  # pending | done | cancelled
    schedule: str = ""
    repeat: str = ""
    trigger: str = ""
    observed_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "description": self.description,
            "status": self.status,
            "schedule": self.schedule,
            "repeat": self.repeat,
            "trigger": self.trigger,
            "observed_at": self.observed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskEntry:
        return cls(
            task_id=data.get("task_id", ""),
            description=data.get("description", ""),
            status=data.get("status", "pending"),
            schedule=data.get("schedule", ""),
            repeat=data.get("repeat", ""),
            trigger=data.get("trigger", ""),
            observed_at=data.get("observed_at", ""),
        )


class TaskStore:
    """JSONL-backed task commitment ledger."""

    _instances: ClassVar[dict[str, TaskStore]] = {}

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else _data_dir() / "tasks.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def for_task(cls, task_id: str) -> TaskStore:
        if task_id not in cls._instances:
            cls._instances[task_id] = cls(_data_dir() / task_id / "tasks.jsonl")
        return cls._instances[task_id]

    def _read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return rows

    def add(self, description: str, *, schedule: str = "", repeat: str = "", trigger: str = "") -> TaskEntry:
        entry = TaskEntry(
            task_id=uuid.uuid4().hex[:12],
            description=description,
            schedule=schedule,
            repeat=repeat,
            trigger=trigger,
        )
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        return entry

    def mark_done(self, task_id: str) -> TaskEntry | None:
        rows = self._read_all()
        for i, row in enumerate(rows):
            if row.get("task_id") == task_id:
                entry = TaskEntry.from_dict(row)
                entry.status = "done"
                rows[i] = entry.to_dict()
                self._rewrite([TaskEntry.from_dict(r) for r in rows])
                return entry
        return None

    def _rewrite(self, entries: list[TaskEntry]) -> None:
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for entry in entries:
                fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
        tmp.replace(self.path)

    def list_pending(self) -> list[TaskEntry]:
        return [
            TaskEntry.from_dict(r)
            for r in self._read_all()
            if r.get("status") == "pending"
        ]

    def as_text(self) -> str:
        entries = self.list_pending()
        if not entries:
            return ""
        lines = ["## 待办任务 (Task Store)"]
        for e in entries:
            sched = f" [计划: {e.schedule}]" if e.schedule else ""
            lines.append(f"- [{e.status}] {e.description}{sched}")
        return "\n".join(lines)


# ── Shared recall ─────────────────────────────────────────────────────


def recall_all_text(task_id: str) -> str:
    """Build a compact text block of all stored memory for LLM context."""
    knowledge = KnowledgeStore.for_task(task_id)
    contacts = ContactStore.for_task(task_id)
    tasks = TaskStore.for_task(task_id)
    parts = [knowledge.as_text(), contacts.as_text(), tasks.as_text()]
    return "\n\n".join(p for p in parts if p)
