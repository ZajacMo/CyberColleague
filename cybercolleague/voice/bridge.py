"""Bridge between Pipecat voice pipeline and Hermes Agent."""

from __future__ import annotations

import asyncio
from typing import Any, Callable

try:
    from structlog import get_logger
except ModuleNotFoundError:
    import logging

    class _KeywordSafeLogger:
        """Small adapter for structlog-style keyword arguments on stdlib logging."""

        def __init__(self, wrapped):
            self._wrapped = wrapped

        def debug(self, message: str, **kwargs) -> None:
            self._wrapped.debug(_format_log_message(message, kwargs))

        def info(self, message: str, **kwargs) -> None:
            self._wrapped.info(_format_log_message(message, kwargs))

        def exception(self, message: str, **kwargs) -> None:
            self._wrapped.exception(_format_log_message(message, kwargs))

    def _format_log_message(message: str, kwargs: dict) -> str:
        if not kwargs:
            return message
        details = " ".join(f"{key}={value}" for key, value in kwargs.items())
        return f"{message} {details}"

    def get_logger(name: str):
        return _KeywordSafeLogger(logging.getLogger(name))

from cybercolleague.meeting.context import MeetingContext
from cybercolleague.meeting.state import MeetingState

logger = get_logger(__name__)


class VoiceAgentBridge:
    """Bridges Pipecat voice I/O with Hermes Agent reasoning.

    This is the core integration point:
    - Voice input (STT) -> Text -> Hermes Agent
    - Agent response -> Text -> Voice output (TTS)
    """

    def __init__(
        self,
        agent: Any,  # Hermes AIAgent instance
        meeting_state: MeetingState,
        on_speak: Callable[[str], None] | None = None,
    ):
        self._agent = agent
        self._meeting_state = meeting_state
        self._context = MeetingContext(
            state=meeting_state,
            recent_transcript=[],
            user_preferences={},
        )
        self._on_speak = on_speak
        self._is_processing = False
        self._pending_utterances: asyncio.Queue[str] = asyncio.Queue()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the bridge processing loop."""
        self._task = asyncio.create_task(self._process_loop())
        logger.info("VoiceAgentBridge started")

    async def stop(self) -> None:
        """Stop the bridge."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("VoiceAgentBridge stopped")

    async def on_transcript(self, text: str, speaker: str = "user") -> None:
        """Handle new transcription from STT.

        Called by Pipecat pipeline when speech is recognized.
        """
        # Add to meeting transcript
        self._meeting_state.add_utterance(speaker=speaker, text=text)
        self._context.recent_transcript = [
            {"speaker": u["speaker"], "text": u["text"]}
            for u in self._meeting_state.transcript[-20:]
        ]

        # Queue for processing
        await self._pending_utterances.put(text)
        logger.debug("Queued utterance", text=text[:50], speaker=speaker)

    async def _process_loop(self) -> None:
        """Main processing loop."""
        while True:
            try:
                text = await self._pending_utterances.get()
                await self._process_utterance(text)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Error processing utterance")

    async def _process_utterance(self, text: str) -> None:
        """Process a single utterance through the agent."""
        if self._is_processing:
            # Skip if already processing (simple debounce)
            logger.debug("Skipping, already processing")
            return

        self._is_processing = True
        try:
            # Check if addressed to us
            if not self._is_addressed(text):
                logger.debug("Not addressed, ignoring")
                return

            # Build system prompt with meeting context
            system_prompt = self._context.build_system_prompt()

            # Call agent (Hermes AIAgent)
            logger.info("Calling agent", text=text[:50])
            response = await self._call_agent(
                user_message=text,
                system_message=system_prompt,
            )

            # Speak response
            if response:
                await self._speak(response)

        finally:
            self._is_processing = False

    def _is_addressed(self, text: str) -> bool:
        """Check if the utterance is addressed to the AI.

        Simple heuristic - can be improved with LLM.
        """
        triggers = [
            "cyber", "colleague", "赛博", "同事",
            "ai", "assistant", "助手",
            "你能", "请帮我", "请问",
        ]
        text_lower = text.lower()
        return any(t in text_lower for t in triggers)

    async def _call_agent(self, user_message: str, system_message: str) -> str:
        """Call the Hermes Agent.

        In full implementation, this would use Hermes' AIAgent class.
        For now, we use a simple LLM call.
        """
        try:
            # TODO: Replace with actual Hermes Agent call
            # from run_agent import AIAgent
            # agent = AIAgent(...)
            # result = agent.run_conversation(...)

            # Placeholder: simple echo with context
            return f"收到，我在听。关于'{user_message[:30]}...'，我需要调用工具来处理。"

        except Exception:
            logger.exception("Agent call failed")
            return "抱歉，我暂时无法处理这个请求。"

    async def _speak(self, text: str) -> None:
        """Send text to TTS for speaking."""
        logger.info("Speaking", text=text[:50])
        if self._on_speak:
            self._on_speak(text)

    async def execute_task(self, instruction: str) -> str:
        """Execute a task during the meeting.

        Called when the user asks us to do something (write code, search, etc.)
        """
        prompt = self._context.build_task_prompt(instruction)

        # TODO: Call Hermes Agent with tools enabled
        # This would trigger tool calls (file_write, shell_exec, etc.)

        return f"任务已收到: {instruction}。执行中..."
