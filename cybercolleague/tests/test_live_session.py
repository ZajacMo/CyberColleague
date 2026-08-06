"""Tests for the stage-1 live watch-and-chat loop."""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextRole, ContextSource, FakeObserver, ObservedSignal
from cybercolleague.context.capture_store import CaptureRecord, CaptureStore
from cybercolleague.workflow import (
    ClarificationQuestion,
    ClarificationStyle,
    LiveSession,
    ObservationIngestor,
    ObservationScheduler,
    WorkflowSession,
)
from cybercolleague.workflow.clarification import AnswerType, InterruptCost


class FixedChat(ChatModel):
    """Return a fixed response while recording inputs."""

    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Record the call and return the configured response."""
        self.calls.append((list(messages), system))
        return self.response


class StreamingChat(ChatModel):
    """Yield fixed response chunks while recording inputs."""

    def __init__(self, chunks: list[str]) -> None:
        self.chunks = chunks
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Return the joined chunks for synchronous callers."""
        self.calls.append((list(messages), system))
        return "".join(self.chunks)

    def reply_stream(self, messages: list[ChatMessage], *, system: str = ""):
        """Yield configured chunks for streaming callers."""
        self.calls.append((list(messages), system))
        yield from self.chunks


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


def test_stream_user_message_sets_goal_and_records_joined_reply():
    """Test streamed live replies are yielded and stored as one history turn."""
    chat = StreamingChat(["明", "白"])
    session = WorkflowSession()
    live = LiveSession(session=session, chat_model=chat)

    chunks = list(live.stream_user_message("帮我读这篇论文"))

    assert chunks == ["明", "白"]
    assert "".join(chunks) == "明白"
    assert session.work.goal == "帮我读这篇论文"
    assert live.history == [
        ChatMessage(role="user", content="帮我读这篇论文"),
        ChatMessage(role="assistant", content="明白"),
    ]
    assert chat.calls[0][0] == [ChatMessage(role="user", content="帮我读这篇论文")]


def test_empty_chat_reply_uses_fallback():
    """Test empty model output reports the real configuration problem."""
    live = LiveSession(session=WorkflowSession(), chat_model=FixedChat(""))

    reply = live.on_user_message("继续看这个页面")

    assert reply == "模型服务暂时没有返回内容，请检查模型配置后重试。"
    assert live.history[-1] == ChatMessage(
        role="assistant", content="模型服务暂时没有返回内容，请检查模型配置后重试。"
    )


def test_structured_context_ingest_does_not_call_the_model():
    """Test files and screens fill their typed slot immediately and offline."""
    chat = FixedChat('{"filled":[],"summary":"model"}')
    session = WorkflowSession()
    session.add_user_goal("Inspect the current report")
    item = session.add_reference(
        content="Current report",
        source=ContextSource.DOCUMENT,
        role=ContextRole.CURRENT_STATE,
    )
    live = LiveSession(session=session, chat_model=chat)

    checklist = live.ingest_context_item(item)

    current_state = next(slot for slot in checklist.slots if slot.key == "current_state")
    assert current_state.value
    assert chat.calls == []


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


def test_enter_reading_dedupes_overlapping_questions_by_id():
    """Test begin and finish overlap is printed once while preserving order."""
    duplicate = ClarificationQuestion(
        id="same_question",
        question="这个问题只应该出现一次？",
        reason="test",
        required=False,
        answer_type=AnswerType.FREE_TEXT,
        interrupt_cost=InterruptCost.MEDIUM,
    )
    later = ClarificationQuestion(
        id="later_question",
        question="后续问题仍然保留？",
        reason="test",
        required=False,
        answer_type=AnswerType.FREE_TEXT,
        interrupt_cost=InterruptCost.MEDIUM,
    )

    class FakeSession:
        def set_clarification_style(self, style):
            self.style = style

        def begin_digestion(self):
            return [duplicate]

        def finish_digestion(self):
            return [duplicate, later]

    live = LiveSession(session=FakeSession(), chat_model=FixedChat("收到"))

    questions = live.enter_reading(style=ClarificationStyle.DEFER)

    assert questions == ["这个问题只应该出现一次？", "后续问题仍然保留？"]


def test_live_session_runs_without_scheduler():
    """Test pure text conversation works when screen observation is disabled."""
    live = LiveSession(session=WorkflowSession(), scheduler=None, chat_model=FixedChat("继续"))

    live.start()
    reply = live.on_user_message("先别看屏幕，只听我说")
    live.stop()

    assert reply == "继续"


def test_latest_screen_image_reads_capture_store_bytes(tmp_path):
    """Test latest screen context resolves to stored PNG bytes."""
    image_bytes = b"fake-png"
    store = CaptureStore(tmp_path)
    record = store.add(CaptureRecord(id="frame1"), image_bytes=image_bytes)
    session = WorkflowSession()
    session.record_opened_resource(
        source=ContextSource.SCREEN,
        title="Screen",
        description="Visible frame",
        metadata={"capture_id": record.id},
    )
    live = LiveSession(session=session, chat_model=FixedChat(""), capture_store=store)

    assert live._latest_screen_image() == image_bytes


def test_user_screen_reference_attaches_latest_frame_once(tmp_path):
    """Test screen-directed chat gets an image without storing it in history."""
    image_bytes = b"fake-png"
    store = CaptureStore(tmp_path)
    record = store.add(CaptureRecord(id="frame1"), image_bytes=image_bytes)
    session = WorkflowSession()
    session.record_opened_resource(
        source=ContextSource.SCREEN,
        title="Screen",
        description="Visible frame",
        metadata={"capture_id": record.id},
    )
    chat = FixedChat("收到")
    live = LiveSession(session=session, chat_model=chat, capture_store=store)

    first = live.on_user_message("看下我屏幕这里")
    second = live.on_user_message("继续讲刚才的背景")

    assert first == "收到"
    assert second == "收到"
    assert chat.calls[0][0][-1].content == "看下我屏幕这里"
    assert chat.calls[0][0][-1].image_bytes == image_bytes
    assert chat.calls[1][0][-1].content == "继续讲刚才的背景"
    assert chat.calls[1][0][-1].image_bytes is None
    assert all(message.image_bytes is None for message in live.history)
