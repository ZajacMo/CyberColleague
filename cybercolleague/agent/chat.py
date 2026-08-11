"""Text chat helpers for Kimi-compatible Anthropic Messages endpoints."""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

_MAX_OPENAI_IMAGE_BYTES = 20 * 1024 * 1024


@dataclass
class ChatMessage:
    """Represent one chat message with optional raster image input."""

    role: str
    content: str
    image_bytes: bytes | None = None


class ChatModel(ABC):
    """Generate assistant replies from text chat history."""

    @abstractmethod
    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Return an assistant reply."""

    def reply_stream(self, messages: list[ChatMessage], *, system: str = "") -> Iterator[str]:
        """Yield assistant reply chunks, falling back to one complete reply."""
        reply = self.reply(messages, system=system)
        if reply:
            yield reply


class KimiChatModel(ChatModel):
    """Text chat over an Anthropic Messages-compatible endpoint."""

    _warned = False

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 5.0,
        failure_cooldown_seconds: float = 30.0,
    ) -> None:
        self.api_key = api_key or os.getenv("KIMI_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
        self.base_url = (
            base_url
            or os.getenv("LLM_BASE_URL")
            or os.getenv("ANTHROPIC_BASE_URL")
            or "https://api.kimi.com/coding/v1"
        ).rstrip("/")
        self.model = (
            model or os.getenv("LLM_MODEL") or os.getenv("ANTHROPIC_MODEL", "kimi-for-coding")
        )
        self.timeout = timeout
        self.failure_cooldown_seconds = max(0.0, failure_cooldown_seconds)
        self._unavailable_until = 0.0

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Return a model reply, or an empty string when unavailable."""
        if not self.api_key:
            self._warn_once("Kimi chat API key is unavailable")
            return ""
        if self._circuit_open():
            return ""

        request = Request(
            self._messages_url(),
            data=json.dumps(self._payload(messages, system)).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except (OSError, URLError, json.JSONDecodeError) as exc:
            self._trip_circuit()
            self._warn_once(f"Kimi chat request failed: {exc}")
            return ""
        self._unavailable_until = 0.0
        return _extract_response_text(raw)

    def reply_stream(self, messages: list[ChatMessage], *, system: str = "") -> Iterator[str]:
        """Yield text chunks from an Anthropic SSE stream when available."""
        if not self.api_key:
            self._warn_once("Kimi chat API key is unavailable")
            return
        if self._circuit_open():
            return

        payload = self._payload(messages, system)
        payload["stream"] = True
        request = Request(
            self._messages_url(),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                for line in response:
                    chunk = _extract_sse_text(line)
                    if chunk:
                        yield chunk
        except (OSError, URLError) as exc:
            self._trip_circuit()
            self._warn_once(f"Kimi chat stream failed: {exc}")
            return

    def _circuit_open(self) -> bool:
        return time.monotonic() < self._unavailable_until

    def _trip_circuit(self) -> None:
        self._unavailable_until = time.monotonic() + self.failure_cooldown_seconds

    def _messages_url(self) -> str:
        base_url = self.base_url
        if base_url.endswith("/v1"):
            return f"{base_url}/messages"
        return f"{base_url}/v1/messages"

    def _payload(self, messages: list[ChatMessage], system: str) -> dict[str, Any]:
        has_image = any(message.image_bytes for message in messages)
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 1024,
            "messages": [_message_payload(message) for message in messages],
        }
        if has_image:
            payload["modalities"] = {"input": ["text", "image"], "output": ["text"]}
        if system.strip():
            payload["system"] = system.strip()
        return payload

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty chat reply", message)


class OpenAICompatibleChatModel(ChatModel):
    """Text chat over an OpenAI-compatible endpoint such as Groq."""

    _warned = False

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout: float = 15.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Return a model reply while preserving useful spoken text."""
        if not self.api_key:
            return ""
        payload_messages: list[dict[str, Any]] = []
        if system.strip():
            payload_messages.append({"role": "system", "content": system.strip()})
        for message in messages:
            payload = _openai_message_payload(message)
            if payload is not None:
                payload_messages.append(payload)
        request_payload: dict[str, Any] = {
            "model": self.model,
            "messages": payload_messages,
            "temperature": 0.1,
            "max_tokens": 1024,
        }
        if _is_groq_endpoint(self.base_url):
            request_payload["reasoning_format"] = "hidden"
        request = Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(request_payload).encode("utf-8"),
            headers={
                "authorization": f"Bearer {self.api_key}",
                "content-type": "application/json",
                "user-agent": "CyberColleague/0.2",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except (OSError, URLError, json.JSONDecodeError) as exc:
            self._warn_once(f"OpenAI-compatible chat request failed: {exc}")
            return ""
        return _extract_openai_response_text(raw)

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty chat reply", message)


class NullChatModel(ChatModel):
    """Offline chat model that returns no reply."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Return an empty reply."""
        return ""


def _settings_llm_config() -> tuple[str, str, str]:
    """Read (api_key, base_url, model) from project settings (.env), if available."""
    try:
        from cybercolleague.config import get_settings

        settings = get_settings()
    except Exception:  # noqa: BLE001 - settings are optional; degrade to env only.
        return "", "", ""
    return (
        getattr(settings, "llm_api_key", "") or "",
        getattr(settings, "llm_base_url", "") or "",
        getattr(settings, "llm_model", "") or "",
    )


def default_chat_model() -> ChatModel:
    """Return the configured chat adapter, otherwise a null chat model."""
    if os.getenv("CYBERCOLLEAGUE_DISABLE_LLM", "").strip().lower() in {"1", "true", "yes"}:
        return NullChatModel()
    try:
        from cybercolleague.config import get_settings

        settings = get_settings()
    except Exception:  # noqa: BLE001
        settings = None
    provider = (
        (os.getenv("LLM_PROVIDER", "") or getattr(settings, "llm_provider", "kimi")).strip().lower()
    )
    if provider in {"groq", "openai"}:
        api_key = (
            os.getenv("LLM_OPENAI_API_KEY", "")
            or getattr(settings, "llm_openai_api_key", "")
            or getattr(settings, "asr_api_key", "")
        )
        base_url = (
            os.getenv("LLM_OPENAI_BASE_URL", "")
            or getattr(settings, "llm_openai_base_url", "")
            or getattr(settings, "asr_base_url", "")
        )
        model = (
            os.getenv("LLM_OPENAI_MODEL", "")
            or getattr(settings, "llm_openai_model", "")
            or "qwen/qwen3.6-27b"
        )
        if api_key and base_url:
            return OpenAICompatibleChatModel(
                api_key=api_key,
                base_url=base_url,
                model=model,
            )

    api_key, base_url, model = _settings_llm_config()
    api_key = api_key or os.getenv("KIMI_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
    if api_key:
        return KimiChatModel(
            api_key=api_key,
            base_url=base_url or None,
            model=model or None,
        )
    return NullChatModel()


def _extract_openai_response_text(raw: dict[str, Any]) -> str:
    choices = raw.get("choices", [])
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message", {})
    if not isinstance(message, dict):
        return ""
    content = message.get("content", "")
    return content.strip() if isinstance(content, str) else ""


def _extract_response_text(raw: dict[str, Any]) -> str:
    parts: list[str] = []
    for block in raw.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            text = str(block.get("text", "")).strip()
            if text:
                parts.append(text)
    return "\n".join(parts).strip()


def _openai_message_payload(message: ChatMessage) -> dict[str, Any] | None:
    """Build one OpenAI-compatible text or multimodal message."""
    content = message.content.strip()
    image_url = _openai_image_data_url(message.image_bytes)
    if image_url:
        return {
            "role": message.role,
            "content": [
                {"type": "text", "text": content or "请查看这张当前屏幕截图。"},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }
    if content:
        return {"role": message.role, "content": content}
    return None


def _is_groq_endpoint(base_url: str) -> bool:
    """Return whether the endpoint is hosted by Groq, without trusting URL substrings."""
    hostname = (urlsplit(base_url).hostname or "").lower()
    return hostname == "groq.com" or hostname.endswith(".groq.com")


def _openai_image_data_url(image_bytes: bytes | None) -> str:
    """Return a bounded data URL for image formats accepted by vision endpoints."""
    if not image_bytes or len(image_bytes) > _MAX_OPENAI_IMAGE_BYTES:
        return ""
    mime_type = _supported_image_mime(image_bytes)
    if not mime_type:
        return ""
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _supported_image_mime(image_bytes: bytes) -> str:
    """Detect supported raster image MIME types from trusted magic bytes."""
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(image_bytes) >= 12 and image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _message_payload(message: ChatMessage) -> dict[str, Any]:
    if not message.image_bytes:
        return {"role": message.role, "content": message.content}
    return {
        "role": message.role,
        "content": [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": base64.b64encode(message.image_bytes).decode("ascii"),
                },
            },
            # An image block must be paired with non-empty text, or Kimi rejects
            # the request with 400 "text content is empty".
            {"type": "text", "text": message.content or "请看这张图片。"},
        ],
    }


def _extract_sse_text(line: bytes | str) -> str:
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    stripped = line.strip()
    if not stripped or not stripped.startswith("data:"):
        return ""
    data = stripped[len("data:") :].strip()
    if not data or data == "[DONE]":
        return ""
    try:
        raw = json.loads(data)
    except json.JSONDecodeError:
        return ""
    if not isinstance(raw, dict):
        return ""
    if raw.get("type") != "content_block_delta":
        return ""
    delta = raw.get("delta")
    if not isinstance(delta, dict):
        return ""
    text = delta.get("text")
    return text if isinstance(text, str) else ""
