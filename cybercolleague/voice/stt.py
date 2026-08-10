"""Speech-to-text — OpenAI-compatible cloud endpoint (Groq)."""

from __future__ import annotations

import json
import logging
import mimetypes
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from urllib import request

from opencc import OpenCC

from cybercolleague.config import get_settings

logger = logging.getLogger(__name__)

_TRADITIONAL_TO_SIMPLIFIED = OpenCC("t2s")
_SIMPLIFIED_CHINESE_PROMPT = "请用简体中文记录中文语音，保留原本出现的英文术语、代码名称和缩写。"


class SpeechToText(ABC):
    """Transcribe audio files into text."""

    @abstractmethod
    def transcribe(self, audio_path: str) -> str:
        """Return transcribed text for an audio file."""


class NullSTT(SpeechToText):
    """STT adapter that returns no transcript (ASR disabled)."""

    def transcribe(self, audio_path: str) -> str:
        """Return an empty transcript."""
        return ""


class OpenAIWhisperSTT(SpeechToText):
    """Cloud transcription via an OpenAI-compatible audio transcription endpoint.

    Used with Groq (https://console.groq.com) which provides Whisper large-v3
    on a generous free tier.  Also works with OpenAI, DeepSeek, or any other
    provider that exposes ``POST /v1/audio/transcriptions``.
    """

    _warned = False

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        try:
            settings = get_settings()
        except Exception:  # noqa: BLE001
            settings = None
        self.api_key = api_key if api_key is not None else getattr(settings, "asr_api_key", "")
        configured_base_url = (
            base_url if base_url is not None else getattr(settings, "asr_base_url", "")
        )
        configured_model = model if model is not None else getattr(settings, "asr_model", "")
        self.base_url = configured_base_url or "https://api.openai.com/v1"
        self.model = configured_model or "whisper-1"

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text, or an empty string when cloud ASR is unavailable."""
        if not self.api_key:
            self._warn_once("ASR API key is not configured; set ASR_API_KEY in .env")
            return ""

        try:
            payload, content_type = self._multipart_body(audio_path)
            endpoint = f"{self.base_url.rstrip('/')}/audio/transcriptions"
            req = request.Request(
                endpoint,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": content_type,
                    "User-Agent": "CyberColleague/0.2",
                },
                method="POST",
            )
            with request.urlopen(req, timeout=60) as response:
                body = response.read().decode("utf-8")
        except Exception as exc:  # noqa: BLE001
            self._warn_once(f"ASR transcription failed: {exc}")
            return ""

        return _to_simplified_chinese(_extract_transcript_text(body))

    def _multipart_body(self, audio_path: str) -> tuple[bytes, str]:
        path = Path(audio_path)
        boundary = f"----CyberColleagueASR{uuid.uuid4().hex}"
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        audio_bytes = path.read_bytes()
        parts = [
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="model"\r\n\r\n'
                f"{self.model}\r\n"
            ).encode(),
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="prompt"\r\n\r\n'
                f"{_SIMPLIFIED_CHINESE_PROMPT}\r\n"
            ).encode(),
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode(),
            audio_bytes,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        return b"".join(parts), f"multipart/form-data; boundary={boundary}"

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


def default_stt() -> SpeechToText:
    """Pick the speech-to-text backend from settings.asr_provider."""
    try:
        settings = get_settings()
    except Exception:  # noqa: BLE001
        return NullSTT()
    provider = getattr(settings, "asr_provider", "openai").strip().lower()
    if provider == "openai":
        return OpenAIWhisperSTT()
    if provider == "none":
        return NullSTT()
    return NullSTT()


def _extract_transcript_text(body: str) -> str:
    """Extract text from a transcription JSON response."""
    try:
        data = json.loads(body)
    except Exception:  # noqa: BLE001
        return ""
    text = data.get("text") if isinstance(data, dict) else ""
    return text.strip() if isinstance(text, str) else ""


def _to_simplified_chinese(text: str) -> str:
    """Normalize Chinese ASR output while leaving English and code untouched."""
    normalized = text.strip()
    return _TRADITIONAL_TO_SIMPLIFIED.convert(normalized).strip() if normalized else ""
