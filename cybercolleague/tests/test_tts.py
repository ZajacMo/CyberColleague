"""Tests for optional text-to-speech adapters."""

from __future__ import annotations

import importlib
import threading
import time

from cybercolleague.voice.tts import EdgeTTS, NullTTS, TextToSpeech, default_tts


def test_null_tts_returns_false():
    """Test offline TTS reports that speech output is unavailable."""
    assert NullTTS().speak("你好") is False


def test_null_tts_split_methods_are_unavailable():
    """Test offline TTS split synthesis/playback methods are no-ops."""
    tts = NullTTS()

    assert tts.synthesize("你好") is None
    assert tts.play_file("/tmp/missing.mp3") is False
    assert tts.speak("你好") is False


def test_speak_async_returns_without_waiting_for_speech():
    """Test async speech dispatch does not block the caller."""

    class SlowTTS(TextToSpeech):
        def __init__(self) -> None:
            self.started = threading.Event()
            self.finished = threading.Event()

        def speak(self, text: str) -> bool:
            self.started.set()
            time.sleep(0.2)
            self.finished.set()
            return True

    tts = SlowTTS()
    started_at = time.perf_counter()

    tts.speak_async("你好")
    elapsed = time.perf_counter() - started_at

    assert elapsed < 0.1
    assert tts.started.wait(1.0)
    assert tts.finished.wait(1.0)


def test_null_tts_speak_async_does_not_raise():
    """Test offline async TTS is a no-op for callers."""
    NullTTS().speak_async("你好")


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
