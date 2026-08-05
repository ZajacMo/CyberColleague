"""Push-to-talk voice input built from microphone recording and STT."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .recorder import AudioRecorder, NullRecorder, default_recorder
from .stt import SpeechToText, default_stt


@runtime_checkable
class PushToTalkRecorder(Protocol):
    """Recorder protocol used by the live REPL push-to-talk command."""

    def start(self) -> bool:
        """Start recording."""

    def stop(self) -> str | None:
        """Stop recording and return a WAV path."""


@dataclass
class VoiceInput:
    """Capture speech from the mic and transcribe it to text."""

    recorder: AudioRecorder = field(default_factory=default_recorder)
    stt: SpeechToText = field(default_factory=default_stt)
    _started: bool = False
    _start_attempted: bool = False

    def start(self) -> bool:
        """Start recording when the recorder supports push-to-talk."""
        self._start_attempted = True
        if not isinstance(self.recorder, PushToTalkRecorder):
            self._started = False
            return False
        self._started = self.recorder.start()
        return self._started

    def stop_and_transcribe(self) -> str:
        """Stop recording, transcribe the audio, and delete the temporary file."""
        if isinstance(self.recorder, NullRecorder):
            self._started = False
            self._start_attempted = False
            return ""
        if not isinstance(self.recorder, PushToTalkRecorder):
            self._started = False
            self._start_attempted = False
            return ""
        if self._start_attempted and not self._started:
            self._start_attempted = False
            return ""

        audio_path = self.recorder.stop()
        self._started = False
        self._start_attempted = False
        if not audio_path:
            return ""
        try:
            return self.stt.transcribe(audio_path).strip()
        finally:
            try:
                os.unlink(audio_path)
            except FileNotFoundError:
                pass
