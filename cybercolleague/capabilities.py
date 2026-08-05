"""Runtime capability detection from configured optional backends."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Capabilities:
    """What the current runtime configuration can use."""

    can_type: bool
    can_see_screen: bool
    can_voice_input: bool
    can_voice_reply: bool


def detect_capabilities(settings: Any | None = None) -> Capabilities:
    """Probe configured backends, degrading safely to typed input only."""
    try:
        resolved_settings = settings if settings is not None else _load_settings()
    except Exception:  # noqa: BLE001 - capability detection must never break startup.
        return _typed_only()

    return Capabilities(
        can_type=True,
        can_see_screen=bool(getattr(resolved_settings, "llm_api_key", "")),
        can_voice_input=_can_use_voice_input(resolved_settings),
        can_voice_reply=_module_available("edge_tts"),
    )


def current_capabilities() -> Capabilities:
    """Return capabilities for the current settings."""
    return detect_capabilities()


def _load_settings() -> Any:
    from cybercolleague.config import get_settings

    return get_settings()


def _typed_only() -> Capabilities:
    return Capabilities(
        can_type=True,
        can_see_screen=False,
        can_voice_input=False,
        can_voice_reply=False,
    )


def _can_use_voice_input(settings: Any) -> bool:
    provider = str(getattr(settings, "asr_provider", "none") or "none").strip().lower()
    if provider == "none":
        return False
    if provider == "local":
        return _module_available("faster_whisper")
    return bool(getattr(settings, "asr_api_key", ""))


def _module_available(module_name: str) -> bool:
    try:
        importlib.import_module(module_name)
    except Exception:  # noqa: BLE001 - optional backends are probed best-effort.
        return False
    return True
