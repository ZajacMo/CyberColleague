"""Vision model helpers for summarizing screen captures."""

from __future__ import annotations

import base64
import json
import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


@dataclass
class VisionSummary:
    """Hold a short visual summary and optional raw response data."""

    text: str
    raw: dict[str, Any] = field(default_factory=dict)


class VisionModel(ABC):
    """Describe image content using a vision-capable model."""

    @abstractmethod
    def describe(self, image_bytes: bytes, *, prompt: str = "") -> VisionSummary:
        """Return a short summary of the image."""


class AnthropicVisionModel(VisionModel):
    """Describe images through an Anthropic Messages-compatible endpoint.

    Compatible with Kimi Coding API's Anthropic Messages-format vision input.
    """

    _warned = False

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 20.0,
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

    def describe(self, image_bytes: bytes, *, prompt: str = "") -> VisionSummary:
        """Return a model summary, or an empty summary when unavailable."""
        if not self.api_key:
            self._warn_once("Anthropic vision API key is unavailable")
            return VisionSummary(text="")

        request = Request(
            self._messages_url(),
            data=json.dumps(self._payload(image_bytes, prompt)).encode("utf-8"),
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
            self._warn_once(f"Anthropic vision request failed: {exc}")
            return VisionSummary(text="")
        return VisionSummary(text=_extract_response_text(raw), raw=raw)

    def _messages_url(self) -> str:
        base_url = self.base_url
        if base_url.endswith("/v1"):
            return f"{base_url}/messages"
        return f"{base_url}/v1/messages"

    def _payload(self, image_bytes: bytes, prompt: str) -> dict[str, Any]:
        text = prompt.strip() or "Summarize the visible screen in one concise sentence."
        return {
            "model": self.model,
            "max_tokens": 256,
            "modalities": {"input": ["text", "image"], "output": ["text"]},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": base64.b64encode(image_bytes).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": text},
                    ],
                }
            ],
        }

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty vision summary", message)


class NullVisionModel(VisionModel):
    """Return no visual summary."""

    def describe(self, image_bytes: bytes, *, prompt: str = "") -> VisionSummary:
        """Return an empty summary."""
        return VisionSummary(text="")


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


def default_vision_model() -> VisionModel:
    """Return a Messages-compatible vision model when configured, otherwise null."""
    api_key, base_url, model = _settings_llm_config()
    api_key = api_key or os.getenv("KIMI_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
    if api_key:
        return AnthropicVisionModel(
            api_key=api_key,
            base_url=base_url or None,
            model=model or None,
        )
    return NullVisionModel()


def _extract_response_text(raw: dict[str, Any]) -> str:
    parts: list[str] = []
    for block in raw.get("content", []):
        if isinstance(block, dict) and block.get("type") == "text":
            text = str(block.get("text", "")).strip()
            if text:
                parts.append(text)
    return "\n".join(parts).strip()
