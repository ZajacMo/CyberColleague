"""Persistent storage for shallow screen capture records."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .intake import ContextSource


@dataclass
class CaptureRecord:
    """Describe one captured frame and its shallow extracted information."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    source: ContextSource = ContextSource.SCREEN
    ocr_text: str = ""
    vision_summary: str = ""
    image_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this capture record to a JSON-friendly dict."""
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat(),
            "source": self.source.value,
            "ocr_text": self.ocr_text,
            "vision_summary": self.vision_summary,
            "image_path": self.image_path,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CaptureRecord:
        """Restore a capture record from a serialized dict."""
        return cls(
            id=data["id"],
            created_at=datetime.fromisoformat(data["created_at"]),
            source=ContextSource(data.get("source", ContextSource.SCREEN.value)),
            ocr_text=data.get("ocr_text", ""),
            vision_summary=data.get("vision_summary", ""),
            image_path=data.get("image_path", ""),
            metadata=data.get("metadata", {}),
        )


@dataclass
class CaptureStore:
    """Store screen frames and extraction records under a local directory."""

    root: Path
    records: list[CaptureRecord] = field(default_factory=list)

    def add(self, record: CaptureRecord, image_bytes: bytes | None = None) -> CaptureRecord:
        """Persist a capture record and optional PNG frame bytes."""
        self.root.mkdir(parents=True, exist_ok=True)
        if image_bytes is not None:
            frames_dir = self.root / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            image_path = Path("frames") / f"{record.id}.png"
            (self.root / image_path).write_bytes(image_bytes)
            record.image_path = image_path.as_posix()

        with (self.root / "records.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
        self.records.append(record)
        return record

    def all(self) -> list[CaptureRecord]:
        """Return all loaded and newly added capture records."""
        return list(self.records)

    def load(self) -> None:
        """Load capture records from disk."""
        self.root.mkdir(parents=True, exist_ok=True)
        self.records = []
        records_path = self.root / "records.jsonl"
        if not records_path.exists():
            return
        with records_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    self.records.append(CaptureRecord.from_dict(json.loads(line)))
