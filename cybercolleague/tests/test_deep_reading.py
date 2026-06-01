"""Tests for stage-2 deep material reading."""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextSource, IntakeDepth, ReadResult
from cybercolleague.workflow import DeepReader, LiveSession, WorkflowSession


class FakeChat(ChatModel):
    """Return configured text while recording calls."""

    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        self.calls.append((list(messages), system))
        return self.response


def test_study_item_returns_summary_and_questions(monkeypatch):
    """Test study_item parses model JSON."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="full material text", ok=True),
    )
    reader = DeepReader(
        chat_model=FakeChat('{"summary":"深度总结","questions":["为什么这样？","风险是什么？"]}')
    )
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.CODE,
        title="module.py",
        uri_or_path="/tmp/module.py",
        content="glance",
    )

    result = reader.study_item(item, goal="理解模块")

    assert result.read_ok is True
    assert result.summary == "深度总结"
    assert result.questions == ["为什么这样？", "风险是什么？"]


def test_study_session_marks_read_material_and_writes_summary(monkeypatch):
    """Test study_session marks successfully read items as studied."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="full material text", ok=True),
    )
    reader = DeepReader(chat_model=FakeChat('{"summary":"总结","questions":["问题？"]}'))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.FILE,
        title="notes.txt",
        uri_or_path="/tmp/notes.txt",
        content="glance",
    )

    results = reader.study_session(session)

    assert len(results) == 1
    assert item.depth == IntakeDepth.STUDIED
    assert item.metadata["deep_summary"] == "总结"
    assert item.metadata["deep_questions"] == ["问题？"]
    assert session.events.events[-1].payload["phase"] == "deep_reading"


def test_study_item_falls_back_when_model_empty(monkeypatch):
    """Test empty LLM output still returns a useful fallback."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="", ok=False, note="no reader"),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.PDF,
        title="paper.pdf",
        uri_or_path="/tmp/paper.pdf",
        content="用户说方法部分重要",
    )

    result = reader.study_item(item)

    assert result.read_ok is False
    assert "用户说方法部分重要" in result.summary
    assert result.questions


def test_live_session_study_materials_delegates():
    """Test LiveSession.study_materials uses its deep reader."""

    class FakeDeepReader:
        def __init__(self) -> None:
            self.session = None

        def study_session(self, session):
            self.session = session
            return ["done"]

    session = WorkflowSession()
    deep_reader = FakeDeepReader()
    live = LiveSession(session=session, deep_reader=deep_reader)

    results = live.study_materials()

    assert results == ["done"]
    assert deep_reader.session is session
