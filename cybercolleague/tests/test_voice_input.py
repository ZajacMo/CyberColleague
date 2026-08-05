"""Tests for push-to-talk voice input."""

from __future__ import annotations

import importlib
import tempfile
from pathlib import Path

from cybercolleague.voice.recorder import AudioRecorder, NullRecorder, default_recorder
from cybercolleague.voice.stt import SpeechToText
from cybercolleague.voice.voice_input import VoiceInput


def test_null_recorder_returns_no_audio():
    """Test offline recorder returns no audio."""
    recorder = NullRecorder()

    assert recorder.record_until_stop() is None
    assert recorder.start() is False
    assert recorder.stop() is None


def test_default_recorder_returns_null_when_sounddevice_missing(monkeypatch):
    """Test missing sounddevice does not break imports or factory calls."""
    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name == "sounddevice":
            raise ModuleNotFoundError(name)
        return real_import_module(name, package)

    monkeypatch.setattr("cybercolleague.voice.recorder.importlib.import_module", fake_import_module)

    assert isinstance(default_recorder(), NullRecorder)


class FakeRecorder(AudioRecorder):
    """Fake push-to-talk recorder returning a prepared audio path."""

    def __init__(self, audio_path: str) -> None:
        self.audio_path = audio_path

    def start(self) -> bool:
        """Pretend recording started."""
        return True

    def stop(self) -> str | None:
        """Return the fake audio path."""
        return self.audio_path

    def record_until_stop(self, *, on_started=None) -> str | None:
        """Return the fake audio path."""
        del on_started
        return self.audio_path


class FakeSTT(SpeechToText):
    """Fake speech-to-text adapter."""

    def transcribe(self, audio_path: str) -> str:
        """Return a fixed transcript."""
        assert Path(audio_path).exists()
        return "  你好，继续看这个页面  "


def test_voice_input_transcribes_and_deletes_temp_audio():
    """Test voice input returns transcript text and removes temporary audio."""
    temp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    temp_path = temp.name
    temp.write(b"fake wav")
    temp.close()

    voice_input = VoiceInput(recorder=FakeRecorder(temp_path), stt=FakeSTT())

    assert voice_input.stop_and_transcribe() == "你好，继续看这个页面"
    assert not Path(temp_path).exists()


def test_voice_input_returns_empty_for_null_recorder():
    """Test unavailable recorder yields empty voice input."""
    voice_input = VoiceInput(recorder=NullRecorder(), stt=FakeSTT())

    assert voice_input.stop_and_transcribe() == ""
