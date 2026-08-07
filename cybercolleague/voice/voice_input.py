"""Push-to-talk voice input built from microphone recording and STT."""

from __future__ import annotations

import os
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .recorder import AudioRecorder, NullRecorder, default_recorder
from .stt import SpeechToText, default_stt


@runtime_checkable
class PushToTalkRecorder(Protocol):
    """Recorder protocol used by the live REPL push-to-talk command."""

    def start(self) -> bool:
        """Start recording."""

    def stop(self) -> str | None:
        """Stop recording and return a WAV path."""


@runtime_checkable
class SegmentedRecorder(Protocol):
    """Recorder that can emit completed utterances while capture continues."""

    def take_segment(self) -> str | None:
        """Return one completed utterance without stopping capture."""

    def stop_segments(self) -> list[str]:
        """Stop capture and return all remaining utterances."""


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
        if self._started:
            warm_up = getattr(self.stt, "warm_up", None)
            if callable(warm_up):
                warm_up()
        return self._started

    def stop_and_transcribe(self) -> str:
        """Stop recording, transcribe the audio, and delete the temporary file."""
        return " ".join(self.stop_and_transcribe_segments()).strip()

    def transcribe_ready_segments(self) -> list[str]:
        """Transcribe utterances closed by a pause while recording continues."""
        if not self._started or not isinstance(self.recorder, SegmentedRecorder):
            return []
        paths: list[str] = []
        while path := self.recorder.take_segment():
            paths.append(path)
        return self._transcribe_paths(paths)

    def transcribe_file(self, audio_path: str) -> str:
        """Transcribe one audio chunk captured by the desktop application."""
        transcripts = self._transcribe_paths([audio_path])
        return transcripts[0] if transcripts else ""

    def input_status(self) -> dict[str, Any]:
        """Expose live input activity for an honest desktop status indicator."""
        status_reader = getattr(self.recorder, "input_status", None)
        if callable(status_reader):
            status = status_reader()
            if isinstance(status, dict):
                return status
        return {
            "recording": self._started,
            "audio_level": 0.0,
            "speech_active": False,
            "has_detected_speech": False,
        }

    def stop_and_transcribe_segments(self) -> list[str]:
        """Stop recording and transcribe every remaining utterance separately."""
        if isinstance(self.recorder, NullRecorder):
            self._started = False
            self._start_attempted = False
            return []
        if not isinstance(self.recorder, PushToTalkRecorder):
            self._started = False
            self._start_attempted = False
            return []
        if self._start_attempted and not self._started:
            self._start_attempted = False
            return []

        audio_paths = (
            self.recorder.stop_segments()
            if isinstance(self.recorder, SegmentedRecorder)
            else [self.recorder.stop()]
        )
        self._started = False
        self._start_attempted = False
        return self._transcribe_paths([path for path in audio_paths if path])

    def _transcribe_paths(self, audio_paths: list[str]) -> list[str]:
        transcripts: list[str] = []
        for audio_path in audio_paths:
            try:
                transcript = self.stt.transcribe(audio_path).strip()
                if transcript:
                    transcripts.append(transcript)
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(audio_path)
        return transcripts
