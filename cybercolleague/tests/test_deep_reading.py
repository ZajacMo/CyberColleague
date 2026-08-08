"""Tests for stage-2 deep material reading."""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextSource, IntakeDepth, ReadResult
from cybercolleague.workflow import DeepReader, DeepReadResult, LiveSession, WorkflowSession
from cybercolleague.workflow.information_checklist import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    IntakeDelta,
    SlotStatus,
)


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
    assert result.read_note == ""
    assert result.evidence_excerpt == "full material text"
    assert result.analysis_ok is True
    assert result.source == "code"
    assert result.uri_or_path == "/tmp/module.py"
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
    assert item.metadata["deep_read_attempted"] is True
    assert item.metadata["deep_read_ok"] is True
    assert item.metadata["deep_evidence_excerpt"] == "full material text"
    assert item.metadata["deep_analysis_ok"] is True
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
    assert result.read_note == "no reader"
    assert result.evidence_excerpt == ""
    assert result.analysis_ok is False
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


def test_live_session_study_materials_feeds_read_summary_into_checklist():
    """Test successful deep summaries fill checklist slots through the engine."""

    class FakeDeepReader:
        def study_session(self, session):
            return [
                DeepReadResult(
                    item_id="item-1",
                    title="paper.pdf",
                    summary="Dataset is ImageNet.",
                    questions=["指标口径是什么？"],
                    read_ok=True,
                )
            ]

    class FakeEngine:
        def __init__(self) -> None:
            self.snapshots: list[dict] = []
            self.texts: list[str] = []

        def compute_delta(
            self,
            checklist_snapshot: dict,
            *,
            text: str = "",
            image_bytes_list: list[bytes] | None = None,
        ) -> IntakeDelta:
            self.snapshots.append(checklist_snapshot)
            self.texts.append(text)
            return IntakeDelta(
                filled=[{"key": "dataset", "value": "ImageNet"}],
                summary="deep summary named dataset",
            )

        def apply_delta(self, checklist: InformationChecklist, delta: IntakeDelta) -> None:
            checklist.slots[0].status = SlotStatus.FILLED
            checklist.slots[0].value = str(delta.filled[0]["value"])
            checklist.summaries.append(delta.summary)

    checklist = InformationChecklist(
        goal="Compare",
        slots=[InfoSlot(key="dataset", description="Which dataset?")],
    )
    engine = FakeEngine()
    live = LiveSession(
        session=WorkflowSession(),
        checklist=checklist,
        checklist_engine=engine,
        deep_reader=FakeDeepReader(),
    )

    live.study_materials()

    assert checklist.slots[0].status == SlotStatus.FILLED
    assert checklist.slots[0].value == "ImageNet"
    assert engine.texts == ["Dataset is ImageNet."]
    assert engine.snapshots[0]["slots"][0]["status"] == "unknown"
    assert live.deep_questions() == ["指标口径是什么？"]


def test_live_session_deep_questions_are_deduplicated_and_removable():
    """Test deep_questions merges cached and metadata questions without repeats."""
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.FILE,
        title="notes.txt",
        uri_or_path="/tmp/notes.txt",
        content="glance",
    )
    item.metadata["deep_questions"] = ["风险是什么？", "下一步？", "风险是什么？"]
    live = LiveSession(session=session)
    live._deep_questions = ["下一步？", "指标？"]

    assert live.deep_questions() == ["下一步？", "指标？", "风险是什么？"]

    live.mark_deep_question_answered("下一步？")

    assert live.deep_questions() == ["指标？", "风险是什么？"]
    assert item.metadata["deep_questions"] == ["风险是什么？", "风险是什么？"]


def test_live_session_study_materials_keeps_strict_hedge_check():
    """Test hedged deep summaries are marked PARTIAL rather than fully confirmed."""

    class FakeDeepReader:
        def study_session(self, session):
            return [
                DeepReadResult(
                    item_id="item-1",
                    title="paper.pdf",
                    summary="数据集还没定，可能用 LongBench。",
                    questions=[],
                    read_ok=True,
                )
            ]

    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"dataset","value":"还没定，可能用 LongBench"}],'
            '"summary":"仍不确定"}'
        )
    )
    checklist = InformationChecklist(
        goal="Compare",
        slots=[InfoSlot(key="dataset", description="Which dataset?")],
    )
    live = LiveSession(
        session=WorkflowSession(),
        checklist=checklist,
        checklist_engine=engine,
        deep_reader=FakeDeepReader(),
    )

    live.study_materials()

    assert checklist.slots[0].status == SlotStatus.PARTIAL
    assert checklist.summaries == ["仍不确定"]
