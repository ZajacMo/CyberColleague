"""Workspace context intake for user explanations, files, screens, and notes."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class ContextSource(Enum):
    """Where a context item came from."""

    USER_SPEECH = "user_speech"
    USER_TEXT = "user_text"
    SCREEN = "screen"
    FILE = "file"
    PDF = "pdf"
    WEBPAGE = "webpage"
    OBSIDIAN = "obsidian"
    CODE = "code"
    TERMINAL = "terminal"
    DATASET = "dataset"
    UNKNOWN = "unknown"


class ContextRole(Enum):
    """How a context item should be used in the task."""

    BACKGROUND = "background"
    GOAL = "goal"
    CONSTRAINT = "constraint"
    IMPORTANT_NOTE = "important_note"
    REFERENCE = "reference"
    CURRENT_STATE = "current_state"
    PROBLEM = "problem"
    DECISION = "decision"
    QUESTION = "question"


class ContextImportance(Enum):
    """User or system assigned importance for a context item."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ContextItem:
    """One piece of task context gathered during a collaborative session."""

    source: ContextSource
    role: ContextRole
    content: str
    title: str = ""
    uri_or_path: str = ""
    importance: ContextImportance = ContextImportance.MEDIUM
    pinned: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def pin(self) -> None:
        """Mark this item as important enough to always include in summaries."""
        self.pinned = True

    def is_high_priority(self) -> bool:
        """Return whether this item should be treated as especially important."""
        return self.pinned or self.importance in {
            ContextImportance.HIGH,
            ContextImportance.CRITICAL,
        }

    def to_prompt_line(self) -> str:
        """Format this item as a compact line for an LLM prompt."""
        parts = [
            f"[{self.source.value}/{self.role.value}]",
        ]
        if self.title:
            parts.append(self.title)
        if self.uri_or_path:
            parts.append(f"({self.uri_or_path})")
        parts.append(self.content)
        return " ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this context item to a JSON-friendly dict."""
        return {
            "id": self.id,
            "source": self.source.value,
            "role": self.role.value,
            "title": self.title,
            "content": self.content,
            "uri_or_path": self.uri_or_path,
            "importance": self.importance.value,
            "pinned": self.pinned,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextItem":
        """Restore a context item from a serialized dict."""
        return cls(
            id=data["id"],
            source=ContextSource(data["source"]),
            role=ContextRole(data["role"]),
            title=data.get("title", ""),
            content=data.get("content", ""),
            uri_or_path=data.get("uri_or_path", ""),
            importance=ContextImportance(data.get("importance", ContextImportance.MEDIUM.value)),
            pinned=data.get("pinned", False),
            metadata=data.get("metadata", {}),
            created_at=datetime.fromisoformat(data["created_at"]),
        )


@dataclass
class WorkspaceContext:
    """Collection of context gathered around one work session."""

    session_id: str
    items: list[ContextItem] = field(default_factory=list)

    def add_item(self, item: ContextItem) -> ContextItem:
        """Add a context item and return it for chaining or inspection."""
        self.items.append(item)
        return item

    def add_user_note(
        self,
        content: str,
        *,
        title: str = "",
        role: ContextRole = ContextRole.IMPORTANT_NOTE,
        importance: ContextImportance = ContextImportance.HIGH,
        pinned: bool = True,
    ) -> ContextItem:
        """Record user-provided guidance, emphasis, or explanation."""
        item = ContextItem(
            source=ContextSource.USER_SPEECH,
            role=role,
            title=title,
            content=content,
            importance=importance,
            pinned=pinned,
        )
        return self.add_item(item)

    def pin_item(self, item_id: str) -> bool:
        """Pin an item by id. Returns True when an item was found."""
        return self.set_item_pinned(item_id, True)

    def set_item_pinned(self, item_id: str, pinned: bool) -> bool:
        """Set whether an item should be included as pinned context."""
        for item in self.items:
            if item.id == item_id:
                item.pinned = pinned
                return True
        return False

    def get_pinned_items(self) -> list[ContextItem]:
        """Return context items explicitly pinned by the user or system."""
        return [item for item in self.items if item.pinned]

    def get_by_source(self, source: ContextSource) -> list[ContextItem]:
        """Return context items from a particular source."""
        return [item for item in self.items if item.source == source]

    def get_by_role(self, role: ContextRole) -> list[ContextItem]:
        """Return context items with a particular role."""
        return [item for item in self.items if item.role == role]

    def build_prompt_context(self, max_items: int = 12) -> str:
        """Build a concise prompt section from the most relevant context items."""
        selected = self._ranked_items()[:max_items]
        if not selected:
            return "Workspace context: none"

        lines = ["Workspace context:"]
        pinned = [item for item in selected if item.pinned]
        regular = [item for item in selected if not item.pinned]

        if pinned:
            lines.append("Pinned context:")
            lines.extend(f"- {item.to_prompt_line()}" for item in pinned)

        if regular:
            lines.append("Additional context:")
            lines.extend(f"- {item.to_prompt_line()}" for item in regular)

        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the workspace context to a JSON-friendly dict."""
        return {
            "session_id": self.session_id,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkspaceContext":
        """Restore workspace context from a serialized dict."""
        return cls(
            session_id=data["session_id"],
            items=[
                ContextItem.from_dict(item)
                for item in data.get("items", [])
            ],
        )

    def _ranked_items(self) -> list[ContextItem]:
        priority = {
            ContextImportance.CRITICAL: 0,
            ContextImportance.HIGH: 1,
            ContextImportance.MEDIUM: 2,
            ContextImportance.LOW: 3,
        }
        return sorted(
            self.items,
            key=lambda item: (
                not item.pinned,
                priority[item.importance],
                item.created_at,
            ),
        )
