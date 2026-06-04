"""Tests for live CLI helper behavior."""

from __future__ import annotations

from cybercolleague.cli import _ask_next_question, _build_qa_queue
from cybercolleague.workflow.information_checklist import (
    InformationChecklist,
    InfoSlot,
    SlotStatus,
)


class FakeLive:
    """Minimal live-session shape for CLI queue tests."""

    def __init__(self) -> None:
        self.checklist = InformationChecklist(
            slots=[
                InfoSlot(key="dataset", description="Which dataset?"),
                InfoSlot(
                    key="baseline",
                    description="Which baseline?",
                    status=SlotStatus.FILLED,
                    value="BERT",
                ),
            ]
        )

    def deep_questions(self) -> list[str]:
        return ["风险是什么？", "指标口径是什么？"]


def test_build_qa_queue_appends_deep_questions_after_missing_slots():
    """Test /done asks checklist holes first, then deep-reading questions."""
    pending, deep_question_by_key = _build_qa_queue(FakeLive())

    assert pending == ["dataset", "deep:0", "deep:1"]
    assert deep_question_by_key == {
        "deep:0": "风险是什么？",
        "deep:1": "指标口径是什么？",
    }


def test_ask_next_question_uses_deep_question_text(capsys):
    """Test deep virtual keys are rendered as their question text."""
    live = FakeLive()

    _ask_next_question(live, ["deep:0"], None, {"deep:0": "风险是什么？"})

    assert capsys.readouterr().out == "助手: 风险是什么？\n"
