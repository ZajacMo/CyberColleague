"""Pipecat voice pipeline configuration."""

from __future__ import annotations

from typing import Any, Callable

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
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.local.audio import LocalAudioTransport
from structlog import get_logger

from cybercolleague.config import get_settings

logger = get_logger(__name__)


class TranscriptionProcessor(FrameProcessor):
    """Receives transcription text and forwards to callback."""

    def __init__(self, on_transcript: Callable[[str], Any]):
        super().__init__()
        self._on_transcript = on_transcript

    async def process_frame(self, frame: Any, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, TextFrame):
            await self._on_transcript(frame.text)

        await self.push_frame(frame, direction)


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
    on_transcript: Callable[[str], Any],
    on_speech_ready: Callable[[bytes], Any] | None = None,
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

    # STT - use Pipecat's WhisperSTTService
    stt = WhisperSTTService(model=stt_model)

    # Transcription callback
    transcript_proc = TranscriptionProcessor(on_transcript=on_transcript)

    # Build pipeline
    pipeline = Pipeline(
        [
            transport.input(),   # Audio input
            stt,                 # Speech-to-text
            transcript_proc,     # Forward transcription
            transport.output(),  # Audio output
        ]
    )

    return pipeline


async def run_voice_pipeline(pipeline: Pipeline) -> None:
    """Run the voice pipeline."""
    task = PipelineTask(pipeline, PipelineParams(allow_interruptions=True))
    runner = PipelineRunner()
    await runner.run(task)
