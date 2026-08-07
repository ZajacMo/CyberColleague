"""Microphone recording adapters with optional sounddevice support."""

from __future__ import annotations

import importlib
import logging
import math
import sys
import tempfile
import threading
import time
import wave
from abc import ABC, abstractmethod
from array import array
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from typing import Any

logger = logging.getLogger(__name__)


class AudioRecorder(ABC):
    """Record microphone audio into a temporary WAV file."""

    @abstractmethod
    def record_until_stop(self, *, on_started: Callable[[], None] | None = None) -> str | None:
        """Record from the mic until stop is signaled, returning a WAV path when available."""


class SoundDeviceRecorder(AudioRecorder):
    """Record mono 16 kHz microphone audio with sounddevice when available."""

    _warned = False

    def __init__(
        self,
        *,
        samplerate: int = 16000,
        channels: int = 1,
        silence_seconds: float = 1.3,
        max_segment_seconds: float = 25.0,
        min_segment_seconds: float = 0.35,
        voice_rms_threshold: float = 420.0,
        pre_roll_seconds: float = 0.25,
        open_timeout_seconds: float = 8.0,
    ) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self.silence_seconds = max(0.2, silence_seconds)
        self.max_segment_seconds = max(2.0, max_segment_seconds)
        self.min_segment_seconds = max(0.1, min_segment_seconds)
        self.voice_rms_threshold = max(1.0, voice_rms_threshold)
        self.pre_roll_seconds = max(0.0, pre_roll_seconds)
        self.open_timeout_seconds = max(1.0, open_timeout_seconds)
        self._stream: Any | None = None
        self._last_error = ""
        self._frames: list[bytes] = []
        self._ready_segments: deque[bytes] = deque()
        self._pre_roll: deque[bytes] = deque()
        self._pre_roll_bytes = 0
        self._speech_active = False
        self._segment_started_at: float | None = None
        self._last_voice_at: float | None = None
        self._latest_rms = 0.0
        self._latest_voiced = False
        self._has_detected_speech = False
        self._lock = threading.Lock()

    def start(self) -> bool:
        """Start background microphone recording."""
        if self._stream is not None:
            return True
        try:
            sd = importlib.import_module("sounddevice")
            self._ensure_input_device(sd)
            with self._lock:
                self._reset_buffers()
            self._last_error = ""

            def callback(indata: Any, frames: int, time: Any, status: Any) -> None:
                del frames, time
                if status:
                    self._warn_once(f"sounddevice input status: {status}")
                audio = indata.copy().tobytes()
                with self._lock:
                    self._accept_frame(audio, time_module=time_module())

            opened: list[Any] = []
            errors: list[Exception] = []
            completed = threading.Event()
            cancelled = threading.Event()

            def open_stream() -> None:
                stream: Any | None = None
                try:
                    stream = sd.InputStream(
                        samplerate=self.samplerate,
                        channels=self.channels,
                        dtype="int16",
                        callback=callback,
                    )
                    stream.start()
                    if cancelled.is_set():
                        stream.stop()
                        stream.close()
                    else:
                        opened.append(stream)
                except Exception as exc:  # noqa: BLE001 - device errors cross a worker boundary.
                    errors.append(exc)
                    if stream is not None:
                        with suppress(Exception):
                            stream.close()
                finally:
                    completed.set()

            worker = threading.Thread(
                target=open_stream,
                name="cybercolleague-microphone-open",
                daemon=True,
            )
            worker.start()
            if not completed.wait(self.open_timeout_seconds):
                cancelled.set()
                self._last_error = "microphone device open timed out"
                self._warn_once(self._last_error)
                return False
            if errors or not opened:
                raise errors[0] if errors else RuntimeError("microphone device did not open")
            self._stream = opened[0]
            return True
        except Exception as exc:  # noqa: BLE001 - microphone input is optional.
            self._stream = None
            self._last_error = str(exc)
            self._warn_once(f"microphone recording unavailable: {exc}")
            return False

    def stop(self) -> str | None:
        """Stop recording and write captured audio to a temporary WAV file."""
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception as exc:  # noqa: BLE001 - best-effort cleanup for optional device.
                self._warn_once(f"microphone stream cleanup failed: {exc}")

        with self._lock:
            self._finalize_segment(force=True)
            audio = b"".join(self._ready_segments)
            self._reset_buffers()
        return self._write_wav(audio)

    def take_segment(self) -> str | None:
        """Return one utterance that ended in a natural pause, without stopping."""
        with self._lock:
            audio = self._ready_segments.popleft() if self._ready_segments else b""
        return self._write_wav(audio)

    def input_status(self) -> dict[str, float | bool | str]:
        """Return an observable microphone level without exposing raw audio."""
        with self._lock:
            normalized_level = min(
                1.0,
                self._latest_rms / max(self.voice_rms_threshold * 6.0, 1.0),
            )
            return {
                "recording": self._stream is not None,
                "audio_level": round(normalized_level, 3),
                "speech_active": self._latest_voiced,
                "has_detected_speech": self._has_detected_speech,
                "error": self._last_error,
            }

    def stop_segments(self) -> list[str]:
        """Stop recording and return every not-yet-consumed utterance separately."""
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception as exc:  # noqa: BLE001 - best-effort cleanup for optional device.
                self._warn_once(f"microphone stream cleanup failed: {exc}")

        with self._lock:
            self._finalize_segment(force=True)
            segments = list(self._ready_segments)
            self._reset_buffers()
        return [path for audio in segments if (path := self._write_wav(audio))]

    def record_until_stop(self, *, on_started: Callable[[], None] | None = None) -> str | None:
        """Record until the supplied callback returns, then write a temporary WAV file."""
        if not self.start():
            return None
        if on_started is not None:
            on_started()
        return self.stop()

    def _accept_frame(self, audio: bytes, *, time_module: float) -> None:
        """Update the pause detector for one PCM frame. Caller must hold the lock."""
        if not audio:
            return
        self._latest_rms = self._pcm_rms(audio)
        voiced = self._latest_rms >= self.voice_rms_threshold
        self._latest_voiced = voiced
        if voiced:
            self._has_detected_speech = True
        if not self._speech_active:
            self._append_pre_roll(audio)
            if not voiced:
                return
            self._speech_active = True
            self._frames = list(self._pre_roll) or [audio]
            self._pre_roll.clear()
            self._pre_roll_bytes = 0
            pre_roll_duration = self._audio_duration(b"".join(self._frames))
            self._segment_started_at = time_module - pre_roll_duration
            self._last_voice_at = time_module
        else:
            self._frames.append(audio)
            if voiced:
                self._last_voice_at = time_module

        started_at = (
            self._segment_started_at if self._segment_started_at is not None else time_module
        )
        last_voice_at = self._last_voice_at if self._last_voice_at is not None else time_module
        segment_age = time_module - started_at
        silence_age = time_module - last_voice_at
        if segment_age >= self.max_segment_seconds or (
            not voiced and silence_age >= self.silence_seconds
        ):
            self._finalize_segment(force=False)

    def _finalize_segment(self, *, force: bool) -> None:
        """Move the active utterance into the ready queue. Caller must hold the lock."""
        if not self._speech_active:
            return
        audio = b"".join(self._frames)
        if audio and (force or self._audio_duration(audio) >= self.min_segment_seconds):
            self._ready_segments.append(audio)
        self._frames = []
        self._speech_active = False
        self._segment_started_at = None
        self._last_voice_at = None
        self._latest_rms = 0.0
        self._latest_voiced = False
        self._has_detected_speech = False

    def _append_pre_roll(self, audio: bytes) -> None:
        self._pre_roll.append(audio)
        self._pre_roll_bytes += len(audio)
        byte_limit = int(self.samplerate * self.channels * 2 * self.pre_roll_seconds)
        while self._pre_roll and self._pre_roll_bytes > byte_limit:
            self._pre_roll_bytes -= len(self._pre_roll.popleft())

    def _reset_buffers(self) -> None:
        self._frames = []
        self._ready_segments.clear()
        self._pre_roll.clear()
        self._pre_roll_bytes = 0
        self._speech_active = False
        self._segment_started_at = None
        self._last_voice_at = None

    def _write_wav(self, audio: bytes) -> str | None:
        if not audio:
            return None
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            temp_path = temp.name
        try:
            with wave.open(temp_path, "wb") as wav_file:
                wav_file.setnchannels(self.channels)
                wav_file.setsampwidth(2)
                wav_file.setframerate(self.samplerate)
                wav_file.writeframes(audio)
            return temp_path
        except Exception as exc:  # noqa: BLE001 - recording output is optional.
            self._warn_once(f"microphone WAV write failed: {exc}")
            return None

    def _audio_duration(self, audio: bytes) -> float:
        bytes_per_second = self.samplerate * self.channels * 2
        return len(audio) / bytes_per_second if bytes_per_second else 0.0

    @staticmethod
    def _pcm_rms(audio: bytes) -> float:
        samples = array("h")
        samples.frombytes(audio)
        if sys.byteorder != "little":
            samples.byteswap()
        if not samples:
            return 0.0
        return math.sqrt(sum(sample * sample for sample in samples) / len(samples))

    @staticmethod
    def _ensure_input_device(sd: Any) -> None:
        device = sd.query_devices(kind="input")
        if isinstance(device, dict) and device.get("max_input_channels", 0) <= 0:
            raise RuntimeError("no input device available")

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to no microphone input", message)


class NullRecorder(AudioRecorder):
    """Offline recorder that produces no audio."""

    def start(self) -> bool:
        """Return false because microphone recording is unavailable."""
        return False

    def stop(self) -> str | None:
        """Return no recorded audio."""
        return None

    def take_segment(self) -> str | None:
        """Return no completed segment."""
        return None

    def stop_segments(self) -> list[str]:
        """Return no final segments."""
        return []

    def input_status(self) -> dict[str, float | bool | str]:
        """Report that no microphone stream is available."""
        return {
            "recording": False,
            "audio_level": 0.0,
            "speech_active": False,
            "has_detected_speech": False,
            "error": "microphone recorder is unavailable",
        }

    def record_until_stop(self, *, on_started: Callable[[], None] | None = None) -> str | None:
        """Return no recorded audio."""
        del on_started
        return None


def default_recorder() -> AudioRecorder:
    """Return sounddevice recorder when importable with an input device, otherwise null recorder."""
    try:
        sd = importlib.import_module("sounddevice")
        SoundDeviceRecorder._ensure_input_device(sd)
    except Exception:
        return NullRecorder()
    return SoundDeviceRecorder()


def time_module() -> float:
    """Small seam for deterministic pause-detector tests."""
    return time.monotonic()
