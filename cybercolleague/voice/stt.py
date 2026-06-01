"""Speech-to-text adapters with optional faster-whisper support."""

from __future__ import annotations

import importlib
import logging
from abc import ABC, abstractmethod
from typing import Any

from cybercolleague.config import get_settings

logger = logging.getLogger(__name__)


class SpeechToText(ABC):
    """Transcribe audio files into text."""

    @abstractmethod
    def transcribe(self, audio_path: str) -> str:
        """Return transcribed text for an audio file."""


class FasterWhisperSTT(SpeechToText):
    """Transcribe audio files with faster-whisper when available."""

    _warned = False

    def __init__(self, *, model_name: str | None = None) -> None:
        self.model_name = model_name or get_settings().whisper_model or "base"
        self._model: Any | None = None

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text, or an empty string on optional dependency failure."""
        try:
            model = self._load_model()
            segments, _info = model.transcribe(audio_path, language="zh")
            return " ".join(segment.text.strip() for segment in segments if segment.text.strip()).strip()
        except Exception as exc:  # noqa: BLE001 - STT is optional runtime capability.
            self._warn_once(f"faster-whisper transcription failed: {exc}")
            return ""

    def _load_model(self) -> Any:
        if self._model is None:
            module = importlib.import_module("faster_whisper")
            self._model = module.WhisperModel(self.model_name)
        return self._model

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


class NullSTT(SpeechToText):
    """Offline STT adapter that returns no transcript."""

    def transcribe(self, audio_path: str) -> str:
        """Return an empty transcript."""
        return ""


def default_stt() -> SpeechToText:
    """Return faster-whisper STT when importable, otherwise null STT."""
    try:
        importlib.import_module("faster_whisper")
    except Exception:
        return NullSTT()
    return FasterWhisperSTT()
