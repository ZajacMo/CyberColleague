"""Speech-to-text adapters with optional faster-whisper support."""

from __future__ import annotations

import importlib
import json
import logging
import mimetypes
import os
import re
import threading
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from urllib import request

from cybercolleague.config import get_settings

logger = logging.getLogger(__name__)


class SpeechToText(ABC):
    """Transcribe audio files into text."""

    @abstractmethod
    def transcribe(self, audio_path: str) -> str:
        """Return transcribed text for an audio file."""


class FasterWhisperSTT(SpeechToText):
    """Transcribe audio files with faster-whisper when available."""

    _warned = False

    def __init__(self, *, model_name: str | None = None) -> None:
        bundled_model = os.getenv("CYBERCOLLEAGUE_WHISPER_MODEL", "").strip()
        self.model_name = model_name or bundled_model or get_settings().whisper_model or "large-v3-turbo"
        self._model: Any | None = None
        self._model_lock = threading.Lock()
        self._warmup_thread: threading.Thread | None = None

    def warm_up(self) -> None:
        """Load model weights in the background while the user starts speaking."""
        if self._model is not None:
            return
        if self._warmup_thread is not None and self._warmup_thread.is_alive():
            return

        def load() -> None:
            try:
                self._load_model()
            except Exception as exc:  # noqa: BLE001 - optional local STT capability.
                self._warn_once(f"faster-whisper warm-up failed: {exc}")

        self._warmup_thread = threading.Thread(
            target=load,
            name="cybercolleague-stt-warmup",
            daemon=True,
        )
        self._warmup_thread.start()

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text, or an empty string on optional dependency failure."""
        try:
            model = self._load_model()
            segments, _info = model.transcribe(
                audio_path,
                beam_size=5,
                # Do NOT force language — the small model handles Chinese-English
                # code-switching ("Word文件", "baseline用哪个") reasonably well
                # when allowed to auto-detect.  Forcing zh maps English tokens to
                # near-homophone Chinese characters ("Word" → "词").
                # Electron sends short rolling chunks. Without VAD, a silent
                # chunk is often decoded as stock video phrases such as
                # "点赞、转发". Silence must not become project context.
                vad_filter=True,
                vad_parameters={
                    # Laptop microphones can be quiet even while Chromium's
                    # level meter visibly moves. Keep the detector sensitive,
                    # then reject known silence hallucinations below.
                    "threshold": 0.3,
                    "min_speech_duration_ms": 100,
                    "min_silence_duration_ms": 500,
                    "speech_pad_ms": 200,
                },
                condition_on_previous_text=False,
                temperature=0,
                no_speech_threshold=0.6,
                log_prob_threshold=-1.0,
                # Short bilingual prompt — long prompts leak into silent/short
                # chunk output as hallucinated text.
                initial_prompt="中英双语项目介绍，Chinese-English project discussion，",
            )
            transcript = " ".join(
                segment.text.strip() for segment in segments if segment.text.strip()
            ).strip()
            return _clean_transcript(transcript)
        except Exception as exc:  # noqa: BLE001 - STT is optional runtime capability.
            self._warn_once(f"faster-whisper transcription failed: {exc}")
            return ""

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        with self._model_lock:
            if self._model is not None:
                return self._model
            module = importlib.import_module("faster_whisper")
            # A deterministic CPU int8 runtime is faster on Apple Silicon and
            # avoids ctranslate2 selecting unsupported float16 execution.
            try:
                # Prefer an already downloaded model without making a network
                # request. Hugging Face metadata checks can fail or stall on a
                # restricted network even when every model file is cached.
                self._model = module.WhisperModel(
                    self.model_name,
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                )
            except Exception:
                # A first-time install still gets the normal download path.
                self._model = module.WhisperModel(
                    self.model_name,
                    device="cpu",
                    compute_type="int8",
                )
        return self._model

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


class NullSTT(SpeechToText):
    """Offline STT adapter that returns no transcript."""

    def transcribe(self, audio_path: str) -> str:
        """Return an empty transcript."""
        return ""


_HALLUCINATION_MARKERS = (
    "请不吝点赞",
    "点赞订阅",
    "点赞转发",
    "转发转发转发",
    "感谢观看",
    "谢谢观看",
    "字幕由",
)

# Substrings that indicate the initial_prompt bled into the output rather than
# the user actually saying them.  Kept separate from _HALLUCINATION_MARKERS
# because these are specific to our prompt, not stock video phrases.
_PROMPT_BLEED_MARKERS = (
    "以下是用户用中文",
    "以下是用户用英文",
    "介绍电脑上的项目",
    "or英文介绍",
    "or English",
    "describing a project in Chinese or English",
)


def _clean_transcript(text: str) -> str:
    """Reject common silence hallucinations before they enter project memory."""
    normalized = re.sub(r"\s+", " ", text).strip()
    compact = re.sub(r"[\s\W_]+", "", normalized, flags=re.UNICODE).lower()
    if not compact:
        return ""
    if compact in {"赛博同事", "cybercolleague"}:
        return ""
    if any(marker in compact for marker in _HALLUCINATION_MARKERS):
        return ""
    if compact.count("转发") >= 3 or compact.count("点赞") >= 2:
        return ""
    # Prompt text bleeding into output is pure hallucination
    if any(marker in normalized for marker in _PROMPT_BLEED_MARKERS):
        return ""
    return normalized


class OpenAIWhisperSTT(SpeechToText):
    """Cloud transcription via an OpenAI-compatible audio transcription endpoint."""

    _warned = False

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        try:
            settings = get_settings()
        except Exception:  # noqa: BLE001 - STT must remain optional when settings fail.
            settings = None
        self.api_key = api_key if api_key is not None else getattr(settings, "asr_api_key", "")
        configured_base_url = (
            base_url if base_url is not None else getattr(settings, "asr_base_url", "")
        )
        configured_model = model if model is not None else getattr(settings, "asr_model", "")
        self.base_url = configured_base_url or "https://api.openai.com/v1"
        self.model = configured_model or "whisper-1"

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text, or an empty string when cloud ASR is unavailable."""
        if not self.api_key:
            self._warn_once("OpenAI-compatible ASR key is not configured")
            return ""

        try:
            payload, content_type = self._multipart_body(audio_path)
            endpoint = f"{self.base_url.rstrip('/')}/audio/transcriptions"
            req = request.Request(
                endpoint,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": content_type,
                },
                method="POST",
            )
            with request.urlopen(req, timeout=60) as response:
                body = response.read().decode("utf-8")
        except Exception as exc:  # noqa: BLE001 - STT is optional runtime capability.
            self._warn_once(f"OpenAI-compatible ASR transcription failed: {exc}")
            return ""

        return _extract_transcript_text(body)

    def _multipart_body(self, audio_path: str) -> tuple[bytes, str]:
        path = Path(audio_path)
        boundary = f"----CyberColleagueASR{uuid.uuid4().hex}"
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        audio_bytes = path.read_bytes()
        parts = [
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="model"\r\n\r\n'
                f"{self.model}\r\n"
            ).encode(),
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode(),
            audio_bytes,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
        return b"".join(parts), f"multipart/form-data; boundary={boundary}"

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


class SenseVoiceSTT(SpeechToText):
    """Local SenseVoice-Small ONNX — excellent Chinese + code-switching, no GPU needed.

    Alibaba's open-source model (234 MB).  Far better Chinese accuracy than
    Whisper, handles Chinese-English code-switching naturally, and auto-detects
    language.  Runs ~17x realtime on CPU.  Free, no API key required.
    """

    _warned = False

    def __init__(self) -> None:
        self._model: Any = None

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text via local SenseVoice-Small ONNX model."""
        if self._model is None:
            try:
                self._load_model()
            except Exception as exc:  # noqa: BLE001
                self._warn_once(f"SenseVoice model load failed: {exc}")
                return ""
        if self._model is None:
            return ""

        try:
            results = self._model(
                [str(audio_path)],
                language="auto",
                use_itn=True,
            )
            if results and len(results) > 0:
                text = str(results[0].get("text", "") if isinstance(results[0], dict) else results[0])
                return text.strip()
            return ""
        except Exception as exc:  # noqa: BLE001
            self._warn_once(f"SenseVoice transcription failed: {exc}")
            return ""

    def _load_model(self) -> None:
        from funasr_onnx import SenseVoiceSmall

        self._model = SenseVoiceSmall(
            model_dir=os.getenv("SENSEVOICE_MODEL_DIR", "").strip() or None,
            quantize=True,
        )

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


class VolcengineSTT(SpeechToText):
    """Transcribe via Volcengine (Doubao) BigModel ASR — streaming large-model STT.

    Uses the ``doubao-speech`` package which wraps Volcengine's WebSocket-based
    BigModel ASR endpoints.  This is the best option for Chinese-English
    code-switching and noisy laptop-microphone input.

    Requires ``VOLC_APP_ID`` and ``VOLC_ACCESS_TOKEN`` environment variables.
    Create an app at https://console.volcengine.com/speech/app and copy the
    credentials.
    """

    _warned = False

    def __init__(
        self,
        *,
        app_id: str | None = None,
        access_token: str | None = None,
        resource_id: str | None = None,
    ) -> None:
        try:
            settings = get_settings()
        except Exception:  # noqa: BLE001
            settings = None
        self.app_id = (
            app_id
            or os.getenv("VOLC_APP_ID", "").strip()
            or getattr(settings, "asr_volc_app_id", "")
        )
        self.access_token = (
            access_token
            or os.getenv("VOLC_ACCESS_TOKEN", "").strip()
            or getattr(settings, "asr_volc_access_token", "")
        )
        self.resource_id = (
            resource_id
            or os.getenv("VOLC_ASR_RESOURCE_ID", "").strip()
            or getattr(settings, "asr_volc_resource_id", "")
            or "volc.bigasr.auc_turbo"
        )

    def transcribe(self, audio_path: str) -> str:
        """Return transcript text via Volcengine BigModel ASR."""
        if not self.app_id or not self.access_token:
            self._warn_once(
                "Volcengine ASR credentials not configured; "
                "set VOLC_APP_ID + VOLC_ACCESS_TOKEN in .env"
            )
            return ""

        try:
            from doubao_speech import transcribe
        except ImportError:
            self._warn_once(
                "doubao-speech package is not installed; "
                "run: uv add doubao-speech"
            )
            return ""

        try:
            text = transcribe(
                audio_path,
                app_id=self.app_id,
                access_token=self.access_token,
                resource_id=self.resource_id,
            )
            return text.strip()
        except Exception as exc:  # noqa: BLE001
            self._warn_once(f"Volcengine ASR transcription failed: {exc}")
            return ""

    @classmethod
    def _warn_once(cls, message: str) -> None:
        if cls._warned:
            return
        cls._warned = True
        logger.warning("%s; falling back to empty transcript", message)


def default_stt() -> SpeechToText:
    """Pick the speech-to-text backend from settings.asr_provider."""
    try:
        settings = get_settings()
    except Exception:  # noqa: BLE001 - STT is optional; fail closed.
        return NullSTT()
    provider = getattr(settings, "asr_provider", "local").strip().lower()
    if provider == "openai":
        return OpenAIWhisperSTT()
    if provider == "sensevoice":
        return SenseVoiceSTT()
    if provider == "volcengine":
        return VolcengineSTT()
    if provider == "none":
        return NullSTT()
    if provider == "local":
        try:
            importlib.import_module("faster_whisper")
        except Exception:
            return NullSTT()
        return FasterWhisperSTT()
    return NullSTT()


def _extract_transcript_text(body: str) -> str:
    """Extract text from a transcription JSON response."""
    try:
        data = json.loads(body)
    except Exception:  # noqa: BLE001 - providers may return non-JSON errors.
        return ""
    text = data.get("text") if isinstance(data, dict) else ""
    return text.strip() if isinstance(text, str) else ""
