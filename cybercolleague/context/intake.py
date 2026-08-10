"""Workspace context intake for user explanations, files, screens, and notes."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import PurePath
from typing import Any
from urllib.parse import urlparse


class ContextSource(Enum):
    """Where a context item came from."""

    USER_SPEECH = "user_speech"
    USER_TEXT = "user_text"
    SCREEN = "screen"
    FILE = "file"
    PDF = "pdf"
    DOCUMENT = "document"
    IMAGE = "image"
    SPREADSHEET = "spreadsheet"
    PRESENTATION = "presentation"
    WEBPAGE = "webpage"
    OBSIDIAN = "obsidian"
    CODE = "code"
    TERMINAL = "terminal"
    DATASET = "dataset"
    WORKSPACE_MEMORY = "workspace-memory"
    HERMES_MEMORY = "hermes-memory"
    UNKNOWN = "unknown"


_CODE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".css",
    ".go",
    ".html",
    ".java",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".py",
    ".rs",
    ".sh",
    ".sql",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
}
_DATASET_SUFFIXES = {".csv", ".db", ".jsonl", ".parquet", ".sqlite", ".tsv"}
_DOCUMENT_SUFFIXES = {".doc", ".docx", ".odt", ".pages", ".rtf", ".txt"}
_IMAGE_SUFFIXES = {
    ".bmp",
    ".gif",
    ".heic",
    ".jpeg",
    ".jpg",
    ".png",
    ".svg",
    ".tif",
    ".tiff",
    ".webp",
}
_PRESENTATION_SUFFIXES = {".key", ".ppt", ".pptx"}
_SPREADSHEET_SUFFIXES = {".numbers", ".ods", ".xls", ".xlsx"}

# Sources that represent concrete work artifacts the assistant should read
# thoroughly during deep intake, as opposed to transient speech or screen.
WORK_MATERIAL_SOURCES = {
    ContextSource.CODE,
    ContextSource.DATASET,
    ContextSource.DOCUMENT,
    ContextSource.FILE,
    ContextSource.OBSIDIAN,
    ContextSource.PDF,
    ContextSource.PRESENTATION,
    ContextSource.SCREEN,
    ContextSource.SPREADSHEET,
}


def infer_context_source(
    *,
    uri_or_path: str = "",
    title: str = "",
    mime_type: str = "",
) -> ContextSource:
    """Infer a broad context source from a URL, local path, title, or MIME type."""
    normalized_mime = mime_type.strip().lower()
    if normalized_mime:
        if normalized_mime == "application/pdf":
            return ContextSource.PDF
        if normalized_mime.startswith("image/"):
            return ContextSource.IMAGE
        if normalized_mime in {"text/html", "application/xhtml+xml"}:
            return ContextSource.WEBPAGE
        if "spreadsheet" in normalized_mime or "excel" in normalized_mime:
            return ContextSource.SPREADSHEET
        if "presentation" in normalized_mime or "powerpoint" in normalized_mime:
            return ContextSource.PRESENTATION
        if "wordprocessingml" in normalized_mime or "msword" in normalized_mime:
            return ContextSource.DOCUMENT

    value = (uri_or_path or title).strip()
    if not value:
        return ContextSource.UNKNOWN

    parsed = urlparse(value)
    if parsed.scheme == "obsidian":
        return ContextSource.OBSIDIAN

    suffix = PurePath(parsed.path or value).suffix.lower()
    if parsed.scheme in {"http", "https"}:
        web_source = _infer_web_document_source(parsed.netloc, parsed.path)
        if web_source is not None:
            return web_source
        suffix_source = _infer_suffix_source(suffix)
        return suffix_source or ContextSource.WEBPAGE

    suffix_source = _infer_suffix_source(suffix)
    if suffix_source is not None:
        return suffix_source
    return ContextSource.UNKNOWN


def _infer_suffix_source(suffix: str) -> ContextSource | None:
    if suffix == ".pdf":
        return ContextSource.PDF
    if suffix in _IMAGE_SUFFIXES:
        return ContextSource.IMAGE
    if suffix in _DOCUMENT_SUFFIXES:
        return ContextSource.DOCUMENT
    if suffix in _SPREADSHEET_SUFFIXES:
        return ContextSource.SPREADSHEET
    if suffix in _PRESENTATION_SUFFIXES:
        return ContextSource.PRESENTATION
    if suffix in _DATASET_SUFFIXES:
        return ContextSource.DATASET
    if suffix in _CODE_SUFFIXES:
        return ContextSource.CODE
    if suffix:
        return ContextSource.FILE
    return None


def _infer_web_document_source(netloc: str, path: str) -> ContextSource | None:
    host = netloc.lower()
    normalized_path = path.lower()
    if host.endswith("docs.google.com"):
        if normalized_path.startswith("/document/"):
            return ContextSource.DOCUMENT
        if normalized_path.startswith("/spreadsheets/"):
            return ContextSource.SPREADSHEET
        if normalized_path.startswith("/presentation/"):
            return ContextSource.PRESENTATION
    if (
        "sharepoint.com" in host
        or host.endswith("office.com")
        or host.endswith("officeapps.live.com")
    ):
        if "/word/" in normalized_path or normalized_path.startswith("/:w:"):
            return ContextSource.DOCUMENT
        if "/excel/" in normalized_path or normalized_path.startswith("/:x:"):
            return ContextSource.SPREADSHEET
        if "/powerpoint/" in normalized_path or normalized_path.startswith("/:p:"):
            return ContextSource.PRESENTATION
    return None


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


def infer_context_role(text: str) -> ContextRole:
    """Infer how a resource should be used from a short user explanation."""
    normalized = text.strip().lower()
    if not normalized:
        return ContextRole.IMPORTANT_NOTE

    if any(keyword in normalized for keyword in ("goal", "target", "deliverable", "output")):
        return ContextRole.GOAL
    if any(keyword in normalized for keyword in ("current", "progress", "state", "status")):
        return ContextRole.CURRENT_STATE
    if any(keyword in normalized for keyword in ("problem", "bug", "error", "issue", "failure")):
        return ContextRole.PROBLEM
    if any(keyword in normalized for keyword in ("constraint", "requirement", "rule", "must")):
        return ContextRole.CONSTRAINT
    if any(keyword in normalized for keyword in ("decision", "choice", "confirmed")):
        return ContextRole.DECISION
    if any(keyword in normalized for keyword in ("question", "unclear", "unknown")):
        return ContextRole.QUESTION
    if any(keyword in normalized for keyword in ("background", "reference", "context", "material")):
        return ContextRole.BACKGROUND
    return ContextRole.IMPORTANT_NOTE


class ContextImportance(Enum):
    """User or system assigned importance for a context item."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IntakeDepth(Enum):
    """How deeply the assistant has taken in a piece of material.

    Stage-1 intake has two layers driven by *when*, not just how thoroughly:

    - ``GLANCED``: shallow, low-latency intake gathered *while the user is still
      talking* — the assistant catches the gist from speech and whatever the
      screen currently shows, so the user can keep talking and ask questions
      without waiting for a full read.
    - ``STUDIED``: deep intake done *after* the live explanation, when the
      assistant reads the referenced material thoroughly on its own. This is
      the layer that surfaces real clarifying questions (stage 2).
    - ``UNREAD``: recorded but not yet taken in at all.
    """

    UNREAD = "unread"
    GLANCED = "glanced"
    STUDIED = "studied"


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
    depth: IntakeDepth = IntakeDepth.UNREAD
    metadata: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def pin(self) -> None:
        """Mark this item as important enough to always include in summaries."""
        self.pinned = True

    def mark_glanced(self) -> None:
        """Record that the assistant caught the gist during the live talk."""
        self.depth = IntakeDepth.GLANCED

    def mark_studied(self) -> None:
        """Record that the assistant has read this material thoroughly."""
        self.depth = IntakeDepth.STUDIED

    def needs_deep_read(self) -> bool:
        """Return whether this material was only glanced, not yet studied."""
        return self.depth in {IntakeDepth.UNREAD, IntakeDepth.GLANCED}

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
            "depth": self.depth.value,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContextItem:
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
            depth=IntakeDepth(data.get("depth", IntakeDepth.UNREAD.value)),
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

    def set_item_role(self, item_id: str, role: ContextRole) -> bool:
        """Set how an item should be used by the workflow."""
        for item in self.items:
            if item.id == item_id:
                item.role = role
                return True
        return False

    def update_item(
        self,
        item_id: str,
        *,
        role: ContextRole | None = None,
        importance: ContextImportance | None = None,
        pinned: bool | None = None,
        note: str = "",
    ) -> ContextItem | None:
        """Update common workflow-facing fields for a context item."""
        for item in self.items:
            if item.id == item_id:
                if role is not None:
                    item.role = role
                if importance is not None:
                    item.importance = importance
                if pinned is not None:
                    item.pinned = pinned
                note_text = note.strip()
                if note_text:
                    if item.content:
                        item.content = f"{item.content}\nUser note: {note_text}"
                    else:
                        item.content = note_text
                return item
        return None

    def get_pinned_items(self) -> list[ContextItem]:
        """Return context items explicitly pinned by the user or system."""
        return [item for item in self.items if item.pinned]

    def get_by_source(self, source: ContextSource) -> list[ContextItem]:
        """Return context items from a particular source."""
        return [item for item in self.items if item.source == source]

    def get_by_role(self, role: ContextRole) -> list[ContextItem]:
        """Return context items with a particular role."""
        return [item for item in self.items if item.role == role]

    def get_unstudied_material(self) -> list[ContextItem]:
        """Return work material that was only glanced, not yet deeply read.

        These are the items the assistant should read on its own during the
        stage-2 digestion phase before acting.
        """
        return [
            item
            for item in self.items
            if item.source in WORK_MATERIAL_SOURCES and item.needs_deep_read()
        ]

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
    def from_dict(cls, data: dict[str, Any]) -> WorkspaceContext:
        """Restore workspace context from a serialized dict."""
        return cls(
            session_id=data["session_id"],
            items=[ContextItem.from_dict(item) for item in data.get("items", [])],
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
