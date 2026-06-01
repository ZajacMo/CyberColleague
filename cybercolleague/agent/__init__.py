"""Agent module — wraps Hermes AIAgent and lightweight chat adapters."""

from .chat import ChatMessage, ChatModel, KimiChatModel, NullChatModel, default_chat_model
from .core import CyberColleagueAgent

__all__ = [
    "ChatMessage",
    "ChatModel",
    "CyberColleagueAgent",
    "KimiChatModel",
    "NullChatModel",
    "default_chat_model",
]
