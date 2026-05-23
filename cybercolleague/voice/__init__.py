"""Voice bridge between Pipecat and Hermes Agent."""

from .bridge import VoiceAgentBridge
from .pipeline import create_voice_pipeline

__all__ = ["VoiceAgentBridge", "create_voice_pipeline"]
