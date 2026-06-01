"""Microphone recording adapters with optional sounddevice support."""

from __future__ import annotations

import importlib
import logging
import tempfile
import threading
import wave
from abc import ABC, abstractmethod
from typing import Any, Callable

logger = logging.getLogger(__name__)


class AudioRecorder(ABC):
    """Record microphone audio into a temporary WAV file."""

    @abstractmethod
    def record_until_stop(self, *, on_started: Callable[[], None] | None = None) -> str | None:
        """Record from the mic until stop is signaled, returning a WAV path when available."""


class SoundDeviceRecorder(AudioRecorder):
    """Record mono 16 kHz microphone audio with sounddevice when available."""

    _warned = False

    def __init__(self, *, samplerate: int = 16000, channels: int = 1) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self._stream: Any | None = None
        self._frames: list[bytes] = []
        self._lock = threading.Lock()

    def start(self) -> bool:
        """Start background microphone recording."""
        if self._stream is not None:
            return True
        try:
            sd = importlib.import_module("sounddevice")
            self._ensure_input_device(sd)
            self._frames = []

            def callback(indata: Any, frames: int, time: Any, status: Any) -> None:
                del frames, time
                if status:
                    self._warn_once(f"sounddevice input status: {status}")
                with self._lock:
                    self._frames.append(indata.copy().tobytes())

            self._stream = sd.InputStream(
                samplerate=self.samplerate,
                channels=self.channels,
                dtype="int16",
                callback=callback,
            )
            self._stream.start()
            return True
        except Exception as exc:  # noqa: BLE001 - microphone input is optional.
            self._stream = None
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
            audio = b"".join(self._frames)
            self._frames = []
        if not audio:
            return None

        temp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        temp_path = temp.name
        temp.close()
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

    def record_until_stop(self, *, on_started: Callable[[], None] | None = None) -> str | None:
        """Record until the supplied callback returns, then write a temporary WAV file."""
        if not self.start():
            return None
        if on_started is not None:
            on_started()
        return self.stop()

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
