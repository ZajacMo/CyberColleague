"""Agent module — wraps Hermes AIAgent, CodeAct execution, and lightweight chat adapters."""

from typing import TYPE_CHECKING, Any

from .chat import (
    ChatMessage,
    ChatModel,
    KimiChatModel,
    NullChatModel,
    OpenAICompatibleChatModel,
    default_chat_model,
)
from .code_act import CodeActActor, CodeActConfig, CodeActTurn, Primitives, PythonExecutionSession
from .steering import (
    AsyncExecutionHandle,
    ExecutionState,
    HandleRegistry,
    SteerableHandle,
    SteeringEvent,
    get_handle_registry,
)

if TYPE_CHECKING:
    from .core import CyberColleagueAgent

__all__ = [
    "AsyncExecutionHandle",
    "ChatMessage",
    "ChatModel",
    "CodeActActor",
    "CodeActConfig",
    "CodeActTurn",
    "CyberColleagueAgent",
    "ExecutionState",
    "HandleRegistry",
    "KimiChatModel",
    "NullChatModel",
    "OpenAICompatibleChatModel",
    "Primitives",
    "PythonExecutionSession",
    "SteerableHandle",
    "SteeringEvent",
    "default_chat_model",
    "get_handle_registry",
]


def __getattr__(name: str) -> Any:
    """Load the heavyweight Hermes agent only when explicitly requested."""
    if name == "CyberColleagueAgent":
        from .core import CyberColleagueAgent

        return CyberColleagueAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
