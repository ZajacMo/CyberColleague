"""Text-to-speech adapters with optional edge-tts support."""

from __future__ import annotations

import asyncio
import importlib
import logging
import platform
import shutil
import subprocess
import tempfile
import threading
from abc import ABC, abstractmethod
from contextlib import suppress
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TTS_VOICE = "zh-CN-XiaoxiaoNeural"
_SPEAK_LOCK = threading.RLock()


class TextToSpeech(ABC):
    """Synthesize and play text."""

    @abstractmethod
    def speak(self, text: str) -> bool:
        """Synthesize and play the text. Return True on success, False if unavailable."""

    def synthesize(self, text: str) -> str | None:
        """Synthesize text to an audio file and return its path, if available."""
        return None

    def play_file(self, path: str) -> bool:
        """Play an existing audio file. Return True on success."""
        return False

    def speak_async(self, text: str) -> None:
        """Synthesize and play text in a background daemon thread."""

        def worker() -> None:
            try:
                with _SPEAK_LOCK:
                    self.speak(text)
            except Exception:  # noqa: BLE001 - async speech must never break callers.
                logger.debug("background speech failed", exc_info=True)

        threading.Thread(target=worker, daemon=True).start()


class EdgeTTS(TextToSpeech):
    """Microsoft Edge TTS using the configured voice when available."""

    _warned = False

    def __init__(self, *, voice: str | None = None, rate: str = "+25%") -> None:
        self.voice = voice or _settings_tts_voice()
        # Speak a bit faster than the default; edge-tts default pace feels slow
        # in a back-and-forth conversation. Format is like "+25%" / "-10%".
        self.rate = rate

    def speak(self, text: str) -> bool:
        """Synthesize text to an MP3 file and play it with a system player."""
        if _player_command("") is None:
            self._warn_once("no supported audio player found")
            return False
        path = self.synthesize(text)
        if path is None:
            return False
        return self.play_file(path)

    def synthesize(self, text: str) -> str | None:
        """Synthesize text to an MP3 temp file and return its path."""
        normalized = text.strip()
        if not normalized:
            return None

        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_file:
                temp_path = Path(temp_file.name)
            asyncio.run(self._save_mp3(normalized, temp_path))
            # edge-tts pads each clip with ~0.5s of leading/trailing silence;
            # trim it so queued sentences play back-to-back like natural speech.
            return _trim_silence(str(temp_path))
        except Exception as exc:  # noqa: BLE001 - TTS is optional runtime capability.
            self._warn_once(f"edge-tts synthesis failed: {exc}")
            if temp_path is not None:
                with suppress(OSError):
                    temp_path.unlink(missing_ok=True)
            return None

    def play_file(self, path: str) -> bool:
        """Play an existing audio file with the system player."""
        try:
            command = _player_command(path)
            if command is None:
                self._warn_once("no supported audio player found")
                return False
            with _SPEAK_LOCK:
                subprocess.run(
                    command,
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            return True
        except Exception as exc:  # noqa: BLE001 - TTS is optional runtime capability.
            self._warn_once(f"edge-tts playback failed: {exc}")
            return False
        finally:
            with suppress(OSError):
                Path(path).unlink(missing_ok=True)

    async def _save_mp3(self, text: str, path: Path) -> None:
        module = importlib.import_module("edge_tts")
        communicate = module.Communicate(text, self.voice, rate=self.rate)
        await communicate.save(str(path))

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to text-only reply", message)


class NullTTS(TextToSpeech):
    """Offline TTS adapter that never speaks."""

    def speak(self, text: str) -> bool:
        """Return False because speech output is unavailable."""
        return False


def default_tts() -> TextToSpeech:
    """Return edge-tts when importable, otherwise null TTS."""
    try:
        importlib.import_module("edge_tts")
    except Exception:
        return NullTTS()
    return EdgeTTS()


def _settings_tts_voice() -> str:
    """Read the configured TTS voice from project settings, if available."""
    try:
        from cybercolleague.config import get_settings

        settings: Any = get_settings()
    except Exception:  # noqa: BLE001 - settings are optional; use default voice.
        return DEFAULT_TTS_VOICE
    return getattr(settings, "tts_voice", "") or DEFAULT_TTS_VOICE


def _trim_silence(path: str) -> str:
    """Trim leading/trailing silence from an audio file with ffmpeg.

    Returns a path to the trimmed file (replacing the original) on success, or
    the original path unchanged when ffmpeg is unavailable or trimming fails —
    speech must keep working without ffmpeg installed.
    """
    if shutil.which("ffmpeg") is None:
        return path
    trimmed = f"{path}.trim.mp3"
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-y", "-i", path,
                # Trim only the leading and trailing silence, NOT pauses inside
                # the clip: cut the head, reverse, cut the new head (old tail),
                # reverse back. A milder -40dB threshold keeps soft onset
                # consonants so quiet syllables are not swallowed.
                "-af",
                "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.1"
                ",areverse"
                ",silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.1"
                ",areverse",
                trimmed,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        if result.returncode != 0 or not Path(trimmed).exists() or Path(trimmed).stat().st_size == 0:
            with suppress(OSError):
                Path(trimmed).unlink(missing_ok=True)
            return path
        with suppress(OSError):
            Path(path).unlink(missing_ok=True)
        return trimmed
    except Exception:  # noqa: BLE001 - trimming is best-effort; fall back to original.
        with suppress(OSError):
            Path(trimmed).unlink(missing_ok=True)
        return path


def _player_command(path: str) -> list[str] | None:
    system = platform.system().lower()
    if system == "darwin":
        return ["afplay", path] if shutil.which("afplay") else None
    if system == "linux":
        if shutil.which("aplay"):
            return ["aplay", path]
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit", path]
        return None
    if system == "windows":
        return ["cmd", "/c", "start", "", path] if shutil.which("cmd") else None
    if shutil.which("ffplay"):
        return ["ffplay", "-nodisp", "-autoexit", path]
    return None
