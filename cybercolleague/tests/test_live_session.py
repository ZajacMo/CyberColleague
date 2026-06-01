"""Tests for the stage-1 live watch-and-chat loop."""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextSource, FakeObserver, ObservedSignal
from cybercolleague.workflow import (
    ClarificationStyle,
    LiveSession,
    ObservationIngestor,
    ObservationScheduler,
    WorkflowSession,
)


class FixedChat(ChatModel):
    """Return a fixed response while recording inputs."""

    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Record the call and return the configured response."""
        self.calls.append((list(messages), system))
        return self.response


def test_on_user_message_sets_goal_then_adds_context():
    """Test first live message becomes the goal and later messages become context."""
    chat = FixedChat("明白")
    session = WorkflowSession()
    live = LiveSession(session=session, chat_model=chat)

    first = live.on_user_message("帮我读这篇论文")
    second = live.on_user_message("重点看实验设置")

    assert first == "明白"
    assert second == "明白"
    assert session.work.goal == "帮我读这篇论文"
    assert session.context.items[-1].content == "重点看实验设置"
    assert [message.role for message in live.history] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert "科研助手学弟" in chat.calls[-1][1]
    assert "重点看实验设置" in chat.calls[-1][1]


def test_empty_chat_reply_uses_fallback():
    """Test empty model output still gives the user a live-loop acknowledgement."""
    live = LiveSession(session=WorkflowSession(), chat_model=FixedChat(""))

    reply = live.on_user_message("继续看这个页面")

    assert reply == "我在听，你继续。"
    assert live.history[-1] == ChatMessage(role="assistant", content="我在听，你继续。")


def test_enter_reading_flushes_deferred_screen_questions():
    """Test observed screen material can produce deferred stage-2 questions."""
    session = WorkflowSession()
    session.add_user_goal("帮我理解屏幕上的实验结果")
    observer = FakeObserver(
        [
            ObservedSignal(
                source=ContextSource.SCREEN,
                title="Screen",
                snippet="A chart and a failing experiment log are visible.",
            )
        ]
    )
    scheduler = ObservationScheduler(
        ingestor=ObservationIngestor(session=session, observer=observer)
    )
    live = LiveSession(session=session, scheduler=scheduler, chat_model=FixedChat("收到"))

    items = scheduler.tick()
    questions = live.enter_reading(style=ClarificationStyle.DEFER)

    assert len(items) == 1
    assert questions == ["我刚才看到的屏幕内容里，哪些部分是这个任务最关键的线索？"]


def test_live_session_runs_without_scheduler():
    """Test pure text conversation works when screen observation is disabled."""
    live = LiveSession(session=WorkflowSession(), scheduler=None, chat_model=FixedChat("继续"))

    live.start()
    reply = live.on_user_message("先别看屏幕，只听我说")
    live.stop()

    assert reply == "继续"
