"""Agent module — wraps Hermes AIAgent and lightweight chat adapters."""

from typing import TYPE_CHECKING, Any

from .chat import (
    ChatMessage,
    ChatModel,
    KimiChatModel,
    NullChatModel,
    OpenAICompatibleChatModel,
    default_chat_model,
)

if TYPE_CHECKING:
    from .core import CyberColleagueAgent

__all__ = [
    "ChatMessage",
    "ChatModel",
    "CyberColleagueAgent",
    "KimiChatModel",
    "NullChatModel",
    "OpenAICompatibleChatModel",
    "default_chat_model",
]


def __getattr__(name: str) -> Any:
    """Load the heavyweight Hermes agent only when explicitly requested."""
    if name == "CyberColleagueAgent":
        from .core import CyberColleagueAgent

        return CyberColleagueAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
