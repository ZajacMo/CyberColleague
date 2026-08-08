"""Voice bridge between Pipecat and Hermes Agent."""

from .bridge import VoiceAgentBridge
from .recorder import AudioRecorder, NullRecorder, SoundDeviceRecorder, default_recorder
from .stt import NullSTT, OpenAIWhisperSTT, SpeechToText, default_stt
from .speech_player import SpeechPlayer
from .tts import EdgeTTS, NullTTS, TextToSpeech, default_tts
from .voice_input import VoiceInput

__all__ = [
    "AudioRecorder",
    "EdgeTTS",
    "NullRecorder",
    "NullSTT",
    "OpenAIWhisperSTT",
    "SpeechToText",
    "SoundDeviceRecorder",
    "SpeechPlayer",
    "NullTTS",
    "TextToSpeech",
    "VoiceAgentBridge",
    "VoiceInput",
    "default_recorder",
    "default_stt",
    "default_tts",
]
