"""CyberColleague Agent — wraps Hermes AIAgent for meeting scenarios.

Instead of re-implementing the agent loop, we delegate to Hermes AIAgent
which provides:
- Full tool calling with 27+ tools
- Retry logic and error recovery
- Context compression
- Session management
- Environment isolation (Docker/SSH)
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import structlog
except ModuleNotFoundError:
    import logging

    structlog = None

from cybercolleague.config import get_settings

# Add Hermes to path (lazy import below)
HERMES_ROOT = Path(get_settings().hermes_root)
from cybercolleague.meeting.state import MeetingState, MeetingStatus

class _KeywordSafeLogger:
    """Small adapter for structlog-style keyword arguments on stdlib logging."""

    def __init__(self, wrapped):
        self._wrapped = wrapped

    def debug(self, message: str, **kwargs) -> None:
        self._wrapped.debug(_format_log_message(message, kwargs))

    def info(self, message: str, **kwargs) -> None:
        self._wrapped.info(_format_log_message(message, kwargs))

    def warning(self, message: str, **kwargs) -> None:
        self._wrapped.warning(_format_log_message(message, kwargs))

    def error(self, message: str, **kwargs) -> None:
        self._wrapped.error(_format_log_message(message, kwargs))


def _format_log_message(message: str, kwargs: dict) -> str:
    if not kwargs:
        return message
    details = " ".join(f"{key}={value}" for key, value in kwargs.items())
    return f"{message} {details}"


logger = (
    structlog.get_logger()
    if structlog is not None
    else _KeywordSafeLogger(logging.getLogger(__name__))
)


class FallbackAgent:
    """Small local fallback used when Hermes is not installed."""

    def chat(self, message: str, stream_callback=None) -> str:
        return (
            "Hermes is not available in this environment yet. "
            f"I received your message and can continue once the agent runtime is configured: {message}"
        )


class CyberColleagueAgent:
    """Meeting-aware agent that delegates to Hermes AIAgent."""

    def __init__(self):
        self.settings = get_settings()
        self.state = MeetingState()

        # Build Hermes AIAgent with Kimi Coding API (lazy import)
        self._agent = self._build_hermes_agent()
        logger.info("CyberColleagueAgent initialized with Hermes AIAgent")

    def _build_hermes_agent(self):
        """Construct Hermes AIAgent with proper configuration."""
        # Lazy import so tests can import the module without Hermes installed
        if str(HERMES_ROOT) not in sys.path:
            sys.path.insert(0, str(HERMES_ROOT))
        try:
            from run_agent import AIAgent
        except ModuleNotFoundError:
            logger.warning(
                "Hermes runtime not found; using local fallback agent",
                hermes_root=str(HERMES_ROOT),
            )
            return FallbackAgent()

        # Get API key from Hermes auth system
        try:
            api_key = self._resolve_api_key()
        except ValueError as exc:
            logger.warning("Hermes credentials unavailable; using local fallback agent", error=str(exc))
            return FallbackAgent()

        # Base URL: strip /v1 for Anthropic SDK (it adds /v1/messages internally)
        base_url = self.settings.llm_base_url
        if base_url.endswith("/v1"):
            base_url = base_url[:-3]

        return AIAgent(
            base_url=base_url,
            api_key=api_key,
            model=self.settings.llm_model,
            api_mode="anthropic_messages",
            max_iterations=10,
            quiet_mode=True,
        )

    def _resolve_api_key(self) -> str:
        """Resolve API key from Hermes auth or environment."""
        # Try Hermes credential pool first
        try:
            from hermes_cli.auth import read_credential_pool
            pool = read_credential_pool()
            if "kimi-coding" in pool:
                return pool["kimi-coding"][0]["access_token"]
        except Exception:
            pass

        # Fallback to environment
        key = self.settings.llm_api_key
        if key and not key.startswith("your_"):
            return key

        raise ValueError(
            "No valid Kimi API key found. "
            "Run: hermes auth add kimi-coding"
        )

    async def process(
        self,
        user_message: str,
        system_prompt: str = "",
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Process a message through Hermes AIAgent.
        
        Args:
            user_message: The user's message
            system_prompt: System prompt for this turn
            context: Additional context (transcript, decisions, etc.)
        
        Returns:
            Agent response string
        """
        # Build enriched prompt with meeting context
        enriched = self._enrich_prompt(user_message, context)

        try:
            # Delegate to Hermes AIAgent
            response = self._agent.chat(
                message=enriched,
                stream_callback=None,
            )
            return response or "No response from agent"
        except Exception as e:
            logger.error("Agent processing failed", error=str(e))
            return f"Error: {str(e)}"

    def _enrich_prompt(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Enrich user message with meeting context."""
        parts = [message]

        if context:
            if "transcript" in context:
                parts.append(f"\n[会议转录]\n{context['transcript']}")
            if "decisions" in context:
                parts.append(f"\n[已做决策]\n{json.dumps(context['decisions'], ensure_ascii=False)}")
            if "action_items" in context:
                parts.append(f"\n[待办事项]\n{json.dumps(context['action_items'], ensure_ascii=False)}")

        return "\n".join(parts)

    # Delegate properties to state machine
    @property
    def status(self) -> MeetingStatus:
        return self.state.status

    def transition(self, new_status: MeetingStatus) -> None:
        self.state.transition(new_status)

    def add_transcript(self, text: str, speaker: str = "unknown") -> None:
        self.state.add_utterance(text, speaker)

    def add_decision(self, text: str) -> None:
        self.state.add_decision(text)

    def add_action_item(self, text: str, assignee: str = "") -> None:
        self.state.add_action_item(text, assignee)
