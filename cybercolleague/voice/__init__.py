"""Voice bridge between Pipecat and Hermes Agent."""

from .bridge import VoiceAgentBridge
from .recorder import AudioRecorder, NullRecorder, SoundDeviceRecorder, default_recorder
from .stt import FasterWhisperSTT, NullSTT, OpenAIWhisperSTT, SpeechToText, default_stt
from .tts import EdgeTTS, NullTTS, TextToSpeech, default_tts
from .voice_input import VoiceInput

__all__ = [
    "AudioRecorder",
    "EdgeTTS",
    "FasterWhisperSTT",
    "NullRecorder",
    "NullSTT",
    "OpenAIWhisperSTT",
    "SpeechToText",
    "SoundDeviceRecorder",
    "NullTTS",
    "TextToSpeech",
    "VoiceAgentBridge",
    "VoiceInput",
    "default_recorder",
    "default_stt",
    "default_tts",
]
