"""Stage-1 live conversation loop for watching and talking at once."""

from __future__ import annotations

from dataclasses import dataclass, field

from cybercolleague.agent import ChatMessage, ChatModel, default_chat_model
from cybercolleague.context import ContextImportance, ContextRole

from .digestion import ClarificationStyle
from .observation_scheduler import ObservationScheduler
from .session import WorkflowSession


@dataclass
class LiveSession:
    """Stage-1 live loop: user talks while the assistant watches the screen."""

    session: WorkflowSession
    scheduler: ObservationScheduler | None = None
    chat_model: ChatModel = field(default_factory=default_chat_model)
    history: list[ChatMessage] = field(default_factory=list)

    def start(self) -> None:
        """Start background screen observation when configured."""
        if self.scheduler is not None:
            self.scheduler.start_background()

    def stop(self) -> None:
        """Stop background screen observation when configured."""
        if self.scheduler is not None:
            self.scheduler.stop()

    def on_user_message(self, text: str) -> str:
        """Process one typed or transcribed user message."""
        normalized = text.strip()
        if not normalized:
            return "我在听，你继续。"

        if not self.session.work.goal:
            self.session.add_user_goal(normalized)
        else:
            self.session.add_user_context(
                normalized,
                title="Live conversation",
                role=ContextRole.IMPORTANT_NOTE,
                importance=ContextImportance.HIGH,
                pinned=True,
            )

        self.history.append(ChatMessage(role="user", content=normalized))
        reply = self.chat_model.reply(self.history, system=self._system_prompt()).strip()
        if not reply:
            reply = "我在听，你继续。"
        self.history.append(ChatMessage(role="assistant", content=reply))
        return reply

    def enter_reading(self, *, style: ClarificationStyle | None = None) -> list[str]:
        """Enter stage-2 reading and return questions to ask the user."""
        if style is not None:
            self.session.set_clarification_style(style)
        surfaced = self.session.begin_digestion()
        flushed = self.session.finish_digestion()
        return [question.question for question in [*surfaced, *flushed]]

    def _system_prompt(self) -> str:
        role = (
            "你是用户的科研助手学弟，正在看用户的屏幕。"
            "简洁回应，先复述你理解的任务推进点；只有不确定或会影响行动时才提问。"
        )
        return f"{role}\n\n{self.session.build_agent_context()}"
