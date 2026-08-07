"""Tests for push-to-talk voice input."""

from __future__ import annotations

import importlib
import os
import tempfile
from array import array
from pathlib import Path

from cybercolleague.voice.recorder import (
    AudioRecorder,
    NullRecorder,
    SoundDeviceRecorder,
    default_recorder,
)
from cybercolleague.voice.stt import SpeechToText
from cybercolleague.voice.voice_input import VoiceInput


def test_null_recorder_returns_no_audio():
    """Test offline recorder returns no audio."""
    recorder = NullRecorder()

    assert recorder.record_until_stop() is None
    assert recorder.start() is False
    assert recorder.stop() is None
    assert recorder.input_status() == {
        "recording": False,
        "audio_level": 0.0,
        "speech_active": False,
        "has_detected_speech": False,
        "error": "microphone recorder is unavailable",
    }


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
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
        temp_path = temp.name
        temp.write(b"fake wav")

    voice_input = VoiceInput(recorder=FakeRecorder(temp_path), stt=FakeSTT())

    assert voice_input.stop_and_transcribe() == "你好，继续看这个页面"
    assert not Path(temp_path).exists()


def test_voice_input_transcribes_desktop_audio_chunk_and_deletes_it():
    """Electron-owned microphone chunks use the same bilingual STT adapter."""
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as temp:
        temp_path = temp.name
        temp.write(b"fake audio")

    voice_input = VoiceInput(recorder=NullRecorder(), stt=FakeSTT())

    assert voice_input.transcribe_file(temp_path) == "你好，继续看这个页面"
    assert not Path(temp_path).exists()


def test_voice_input_returns_empty_for_null_recorder():
    """Test unavailable recorder yields empty voice input."""
    voice_input = VoiceInput(recorder=NullRecorder(), stt=FakeSTT())

    assert voice_input.stop_and_transcribe() == ""


class FakeSegmentedRecorder(FakeRecorder):
    """Return pause-delimited files before the final remainder."""

    def __init__(self, ready_paths: list[str], final_paths: list[str]) -> None:
        super().__init__(final_paths[0])
        self.ready_paths = ready_paths
        self.final_paths = final_paths

    def take_segment(self) -> str | None:
        return self.ready_paths.pop(0) if self.ready_paths else None

    def stop_segments(self) -> list[str]:
        return self.final_paths


def _fake_audio_file() -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
        temp.write(b"fake wav")
        return temp.name


def test_voice_input_transcribes_each_pause_while_recording_continues():
    """Completed utterances are available before the user ends intake."""
    ready_path = _fake_audio_file()
    final_path = _fake_audio_file()
    voice_input = VoiceInput(
        recorder=FakeSegmentedRecorder([ready_path], [final_path]),
        stt=FakeSTT(),
    )

    assert voice_input.start() is True
    assert voice_input.transcribe_ready_segments() == ["你好，继续看这个页面"]
    assert not Path(ready_path).exists()
    assert voice_input.stop_and_transcribe_segments() == ["你好，继续看这个页面"]
    assert not Path(final_path).exists()


def test_sounddevice_recorder_closes_a_segment_after_a_natural_pause():
    """Pause detection emits one WAV without stopping the recorder."""
    recorder = SoundDeviceRecorder(
        samplerate=1000,
        silence_seconds=0.3,
        min_segment_seconds=0.1,
        voice_rms_threshold=100,
        pre_roll_seconds=0.1,
    )
    voiced = array("h", [1000] * 100).tobytes()
    silence = array("h", [0] * 100).tobytes()

    with recorder._lock:
        recorder._accept_frame(voiced, time_module=0.0)
        recorder._accept_frame(silence, time_module=0.1)
        recorder._accept_frame(silence, time_module=0.2)
        recorder._accept_frame(silence, time_module=0.3)

    segment_path = recorder.take_segment()
    assert segment_path is not None
    assert Path(segment_path).exists()
    os.unlink(segment_path)


def test_sounddevice_recorder_reports_live_microphone_activity():
    """The UI can distinguish silence from actual detected speech."""
    recorder = SoundDeviceRecorder(
        samplerate=1000,
        voice_rms_threshold=100,
    )
    voiced = array("h", [900] * 100).tobytes()

    with recorder._lock:
        recorder._accept_frame(voiced, time_module=0.0)
    status = recorder.input_status()

    assert status["speech_active"] is True
    assert status["has_detected_speech"] is True
    assert 0.0 < float(status["audio_level"]) <= 1.0
