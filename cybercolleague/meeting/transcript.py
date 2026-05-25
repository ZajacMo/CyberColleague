"""Transcript management with real-time processing."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable

from structlog import get_logger

logger = get_logger(__name__)


class TranscriptManager:
    """Manages meeting transcript with sliding window and event callbacks."""

    def __init__(self, max_history: int = 1000, window_size: int = 50):
        self._history: deque[dict[str, Any]] = deque(maxlen=max_history)
        self._window_size = window_size
        self._callbacks: list[Callable[[dict[str, Any]], None]] = []

    def add(self, speaker: str, text: str, timestamp: datetime | None = None) -> dict[str, Any]:
        """Add an utterance and notify callbacks."""
        entry = {
            "speaker": speaker,
            "text": text,
            "timestamp": timestamp or datetime.now(timezone.utc),
        }
        self._history.append(entry)

        for callback in self._callbacks:
            try:
                callback(entry)
            except Exception:
                logger.exception("Transcript callback failed")

        return entry

    def get_recent(self, n: int | None = None) -> list[dict[str, Any]]:
        """Get recent utterances."""
        n = n or self._window_size
        return list(self._history)[-n:]

    def get_since(self, timestamp: datetime) -> list[dict[str, Any]]:
        """Get utterances since a given time."""
        return [
            entry for entry in self._history
            if entry["timestamp"] >= timestamp
        ]

    def get_by_speaker(self, speaker: str) -> list[dict[str, Any]]:
        """Get all utterances from a specific speaker."""
        return [
            entry for entry in self._history
            if entry["speaker"] == speaker
        ]

    def on_utterance(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """Register a callback for new utterances."""
        self._callbacks.append(callback)

    def clear(self) -> None:
        """Clear all transcript history."""
        self._history.clear()

    def to_text(self, speaker_prefix: bool = True) -> str:
        """Export transcript as plain text."""
        lines = []
        for entry in self._history:
            prefix = f"{entry['speaker']}: " if speaker_prefix else ""
            lines.append(f"{prefix}{entry['text']}")
        return "\n".join(lines)
