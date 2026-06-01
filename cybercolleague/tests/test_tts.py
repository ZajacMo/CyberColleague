"""Tests for optional text-to-speech adapters."""

from __future__ import annotations

import importlib

from cybercolleague.voice.tts import EdgeTTS, NullTTS, default_tts


def test_null_tts_returns_false():
    """Test offline TTS reports that speech output is unavailable."""
    assert NullTTS().speak("你好") is False


def test_default_tts_returns_null_when_edge_tts_missing(monkeypatch):
    """Test missing edge-tts does not break factory calls."""
    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name == "edge_tts":
            raise ModuleNotFoundError(name)
        return real_import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.tts.importlib.import_module", fake_import_module)

    assert isinstance(default_tts(), NullTTS)


def test_edge_tts_returns_false_when_no_player(monkeypatch):
    """Test missing playback tools fail gracefully without synthesis."""
    monkeypatch.setattr("cybercolleague.voice.tts.shutil.which", lambda _name: None)

    assert EdgeTTS().speak("你好") is False
