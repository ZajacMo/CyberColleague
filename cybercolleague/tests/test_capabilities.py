"""Tests for runtime capability detection."""

from __future__ import annotations

import importlib
from types import SimpleNamespace

from cybercolleague.capabilities import detect_capabilities


def settings(**overrides):
    values = {
        "llm_api_key": "",
        "asr_provider": "none",
        "asr_api_key": "",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def patch_optional_imports(monkeypatch, available: set[str] | None = None) -> None:
    available = available or set()
    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name in {"faster_whisper", "edge_tts"}:
            if name in available:
                return object()
            raise ModuleNotFoundError(name)
        return real_import_module(name, package)

    monkeypatch.setattr(importlib, "import_module", fake_import_module)


def test_llm_key_enables_screen_capability(monkeypatch):
    """Test screen understanding follows LLM key configuration."""
    patch_optional_imports(monkeypatch)

    without_key = detect_capabilities(settings(llm_api_key=""))
    with_key = detect_capabilities(settings(llm_api_key="kimi-key"))

    assert without_key.can_type is True
    assert without_key.can_see_screen is False
    assert with_key.can_see_screen is True


def test_asr_none_disables_voice_input(monkeypatch):
    """Test explicit ASR disablement keeps voice input unavailable."""
    patch_optional_imports(monkeypatch, {"faster_whisper"})

    caps = detect_capabilities(settings(asr_provider="none", asr_api_key="key"))

    assert caps.can_voice_input is False


def test_openai_asr_requires_api_key(monkeypatch):
    """Test cloud ASR requires a configured key."""
    patch_optional_imports(monkeypatch)

    without_key = detect_capabilities(settings(asr_provider="openai", asr_api_key=""))
    with_key = detect_capabilities(settings(asr_provider="openai", asr_api_key="asr-key"))

    assert without_key.can_voice_input is False
    assert with_key.can_voice_input is True


def test_other_cloud_asr_requires_api_key(monkeypatch):
    """Test non-local cloud ASR providers require a configured key."""
    patch_optional_imports(monkeypatch)

    without_key = detect_capabilities(settings(asr_provider="custom", asr_api_key=""))
    with_key = detect_capabilities(settings(asr_provider="custom", asr_api_key="asr-key"))

    assert without_key.can_voice_input is False
    assert with_key.can_voice_input is True


def test_local_asr_follows_faster_whisper_import(monkeypatch):
    """Test local ASR depends on faster-whisper availability."""
    patch_optional_imports(monkeypatch)
    unavailable = detect_capabilities(settings(asr_provider="local"))

    patch_optional_imports(monkeypatch, {"faster_whisper"})
    available = detect_capabilities(settings(asr_provider="local"))

    assert unavailable.can_voice_input is False
    assert available.can_voice_input is True


def test_edge_tts_import_controls_voice_reply(monkeypatch):
    """Test voice replies depend on edge-tts availability."""
    patch_optional_imports(monkeypatch)
    unavailable = detect_capabilities(settings())

    patch_optional_imports(monkeypatch, {"edge_tts"})
    available = detect_capabilities(settings())

    assert unavailable.can_voice_reply is False
    assert available.can_voice_reply is True


def test_detect_capabilities_degrades_to_typed_input_when_settings_fail(monkeypatch):
    """Test settings failures do not raise or enable optional capabilities."""

    def fail_settings():
        raise RuntimeError("settings unavailable")

    monkeypatch.setattr("cybercolleague.config.get_settings", fail_settings)

    caps = detect_capabilities()

    assert caps.can_type is True
    assert caps.can_see_screen is False
    assert caps.can_voice_input is False
    assert caps.can_voice_reply is False
