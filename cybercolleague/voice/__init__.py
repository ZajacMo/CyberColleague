"""Speech input adapters used by desktop information intake."""

from .recorder import AudioRecorder, NullRecorder, SoundDeviceRecorder, default_recorder
from .stt import NullSTT, OpenAIWhisperSTT, SpeechToText, default_stt
from .voice_input import VoiceInput

__all__ = [
    "AudioRecorder",
    "NullRecorder",
    "NullSTT",
    "OpenAIWhisperSTT",
    "SpeechToText",
    "SoundDeviceRecorder",
    "VoiceInput",
    "default_recorder",
    "default_stt",
]
