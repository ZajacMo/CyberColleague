"""Tests for optional speech-to-text adapters."""

from __future__ import annotations

import importlib

from cybercolleague.voice.stt import FasterWhisperSTT, NullSTT, default_stt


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


def test_faster_whisper_transcribe_uses_chinese_language(monkeypatch):
    """Test faster-whisper is explicitly asked to transcribe Chinese."""
    calls = []

    class Segment:
        text = " 你好 "

    class FakeModel:
        def __init__(self, model_name: str) -> None:
            self.model_name = model_name

        def transcribe(self, audio_path: str, **kwargs):
            calls.append((audio_path, kwargs))
            return [Segment()], object()

    class FakeFasterWhisper:
        WhisperModel = FakeModel

    def fake_import_module(name: str, package: str | None = None):
        if name == "faster_whisper":
            return FakeFasterWhisper
        return importlib.import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.stt.importlib.import_module", fake_import_module)

    transcript = FasterWhisperSTT(model_name="tiny").transcribe("audio.wav")

    assert transcript == "你好"
    assert calls == [("audio.wav", {"language": "zh"})]
