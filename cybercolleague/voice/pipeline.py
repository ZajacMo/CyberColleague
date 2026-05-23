"""Pipecat voice pipeline configuration."""

from __future__ import annotations

import os
from typing import Any

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import (
    AudioRawFrame,
    EndFrame,
    TextFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.openai_llm_context import OpenAILLMContext
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.ai_services import STTService, TTSService
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.local.audio import LocalAudioTransport
from structlog import get_logger

from cybercolleague.config import get_settings

logger = get_logger(__name__)


class AudioBufferProcessor(FrameProcessor):
    """Collects audio frames into buffers for STT processing."""

    def __init__(self):
        super().__init__()
        self._buffer: bytes = b""
        self._sample_rate = 16000

    async def process_frame(self, frame: Any, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, AudioRawFrame):
            self._buffer += frame.audio

        elif isinstance(frame, EndFrame):
            # Process complete buffer
            if self._buffer:
                await self._process_buffer()
            self._buffer = b""

    async def _process_buffer(self):
        """Override in subclass to process audio buffer."""
        pass


class TranscriptionProcessor(FrameProcessor):
    """Receives transcription text and forwards to callback."""

    def __init__(self, on_transcript: callable):
        super().__init__()
        self._on_transcript = on_transcript

    async def process_frame(self, frame: Any, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, TextFrame):
            await self._on_transcript(frame.text)

        await self.push_frame(frame, direction)


class SimpleSTT(STTService):
    """Simple STT using faster-whisper."""

    def __init__(self, model_size: str = "base"):
        super().__init__()
        self._model_size = model_size
        self._model = None

    async def start(self, frame: Any):
        await super().start(frame)
        if self._model is None:
            from faster_whisper import WhisperModel

            logger.info("Loading whisper model", model=self._model_size)
            self._model = WhisperModel(
                self._model_size,
                device="cpu",
                compute_type="int8",
            )

    async def run_stt(self, audio: bytes) -> str:
        """Transcribe audio bytes to text."""
        if self._model is None:
            return ""

        import io
        import numpy as np

        # Convert bytes to numpy array
        audio_array = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0

        segments, _ = self._model.transcribe(audio_array, language="zh")
        text = " ".join([segment.text for segment in segments])
        return text.strip()


class SimpleTTS(TTSService):
    """Simple TTS using Edge TTS."""

    def __init__(self, voice: str = "zh-CN-XiaoxiaoNeural"):
        super().__init__()
        self._voice = voice

    async def run_tts(self, text: str) -> bytes:
        """Convert text to speech bytes."""
        import edge_tts
        import asyncio

        communicate = edge_tts.Communicate(text, self._voice)

        # Collect audio data
        audio_bytes = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes += chunk["data"]

        return audio_bytes


def create_vad() -> SileroVADAnalyzer:
    """Create VAD analyzer with settings."""
    settings = get_settings()
    return SileroVADAnalyzer(
        params=VADParams(
            confidence=settings.vad_threshold,
            stop_secs=settings.vad_stop_secs,
            start_secs=0.2,
            min_volume=0.6,
        )
    )


def create_voice_pipeline(
    on_transcript: callable,
    on_speech_ready: callable,
    stt_model: str = "base",
    tts_voice: str = "zh-CN-XiaoxiaoNeural",
) -> Pipeline:
    """Create a voice processing pipeline.

    Args:
        on_transcript: Callback when speech is transcribed
        on_speech_ready: Callback when TTS audio is ready
        stt_model: Whisper model size
        tts_voice: Edge TTS voice

    Returns:
        Configured Pipeline instance
    """
    settings = get_settings()

    # Audio transport (local for now)
    transport = LocalAudioTransport(
        TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            vad_enabled=True,
            vad_analyzer=create_vad(),
            vad_audio_passthrough=True,
        )
    )

    # STT
    stt = SimpleSTT(model_size=stt_model)

    # TTS
    tts = SimpleTTS(voice=tts_voice)

    # Transcription callback
    transcript_proc = TranscriptionProcessor(on_transcript=on_transcript)

    # Build pipeline
    pipeline = Pipeline(
        [
            transport.input(),  # Audio input
            stt,  # Speech-to-text
            transcript_proc,  # Forward transcription
            # LLM would go here in full implementation
            tts,  # Text-to-speech
            transport.output(),  # Audio output
        ]
    )

    return pipeline


async def run_voice_pipeline(pipeline: Pipeline) -> None:
    """Run the voice pipeline."""
    task = PipelineTask(pipeline, PipelineParams(allow_interruptions=True))
    runner = PipelineRunner()
    await runner.run(task)
