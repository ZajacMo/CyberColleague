"""Tests for optional speech-to-text adapters."""

from __future__ import annotations

import importlib

from cybercolleague.voice.stt import NullSTT, default_stt


def test_null_stt_returns_empty():
    """Test offline STT returns no transcript."""
    assert NullSTT().transcribe("audio.wav") == ""


def test_default_stt_returns_null_when_faster_whisper_missing(monkeypatch):
    """Test missing faster-whisper does not break imports or factory calls."""
    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name == "faster_whisper":
            raise ModuleNotFoundError(name)
        return real_import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.stt.importlib.import_module", fake_import_module)

    assert isinstance(default_stt(), NullSTT)
