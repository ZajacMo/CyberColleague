"""Persistent storage for shallow screen capture records."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .intake import ContextSource

DEFAULT_MAX_CAPTURE_RECORDS = 200
DEFAULT_MAX_CAPTURE_BYTES = 256 * 1024 * 1024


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
    max_records: int | None = DEFAULT_MAX_CAPTURE_RECORDS
    max_bytes: int | None = DEFAULT_MAX_CAPTURE_BYTES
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
        if self._enforce_retention():
            self._rewrite_records()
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
        if self._enforce_retention():
            self._rewrite_records()

    def _enforce_retention(self) -> bool:
        removed: list[CaptureRecord] = []

        if self.max_records is not None:
            while len(self.records) > max(1, self.max_records):
                removed.append(self.records.pop(0))

        if self.max_bytes is not None:
            frame_bytes = sum(self._frame_size(record) for record in self.records)
            while frame_bytes > max(0, self.max_bytes) and len(self.records) > 1:
                record = self.records.pop(0)
                frame_bytes -= self._frame_size(record)
                removed.append(record)

        for record in removed:
            frame_path = self._frame_path(record)
            if frame_path is not None:
                frame_path.unlink(missing_ok=True)
        return bool(removed)

    def _frame_size(self, record: CaptureRecord) -> int:
        frame_path = self._frame_path(record)
        if frame_path is None:
            return 0
        try:
            return frame_path.stat().st_size
        except OSError:
            return 0

    def _frame_path(self, record: CaptureRecord) -> Path | None:
        if not record.image_path:
            return None
        root = self.root.resolve()
        candidate = (root / record.image_path).resolve()
        if not candidate.is_relative_to(root):
            return None
        return candidate

    def _rewrite_records(self) -> None:
        records_path = self.root / "records.jsonl"
        temporary_path = self.root / "records.jsonl.tmp"
        contents = "".join(
            json.dumps(record.to_dict(), ensure_ascii=False) + "\n" for record in self.records
        )
        temporary_path.write_text(contents, encoding="utf-8")
        temporary_path.replace(records_path)
