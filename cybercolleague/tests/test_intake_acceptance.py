"""Product acceptance matrix for phase-one gap discovery and filling."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.workflow.information_checklist import (
    ChecklistEngine,
    InformationChecklist,
)


class OfflineChat(ChatModel):
    """Force the deterministic safety path used during provider outages."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return ""


@dataclass(frozen=True)
class IntakeCase:
    name: str
    transcript: str
    ready: bool
    question_contains: str = ""


CASES = [
    IntakeCase("word_delivery", "把屏幕里的四个标题整理成 Word 文档，保存到桌面。", True),
    IntakeCase("local_demo", "用 Python 做一个最小排序算法 Demo，保存到桌面。", True),
    IntakeCase("summary", "阅读当前 PDF，给我一份中文摘要和三条结论。", True),
    IntakeCase("code", "用 React 实现这个页面，交付可运行代码。", True),
    IntakeCase("course_report", "按老师屏幕上的要求写课程报告，输出 Word 文档。", True),
    IntakeCase(
        "reserved_topic",
        "写一份 Word 报告。选题还没决定，必须由我确认。",
        False,
        "选题",
    ),
    IntakeCase(
        "reserved_stack",
        "完成一个本地 Demo。技术栈还没确定，不要替我决定。",
        False,
        "技术栈",
    ),
    IntakeCase(
        "reserved_dataset",
        "输出实验表格。数据集还没选，之后再告诉你。",
        False,
        "数据集",
    ),
    IntakeCase(
        "reserved_metric",
        "生成分析报告。评价指标还没确定，必须由我确认。",
        False,
        "指标",
    ),
    IntakeCase(
        "reserved_deadline",
        "写成 Word 文档。截止时间还没确定，需要我确认。",
        False,
        "时间",
    ),
    IntakeCase(
        "reserved_budget",
        "输出实验结果。预算还没决定，必须由我确认。",
        False,
        "预算",
    ),
    IntakeCase(
        "reserved_output",
        "先整理内容。交付格式还没决定，需要我确认。",
        False,
        "交付",
    ),
    IntakeCase(
        "delegated_colour",
        "做一个网页 Demo。配色还没决定，你直接决定，不用问我。",
        True,
    ),
    IntakeCase(
        "unrelated_unknown",
        "选题就是图算法，写成 Word 报告。页面配色还没决定，你自己选。",
        True,
    ),
    IntakeCase(
        "all_spoken",
        "用 Python 和 PyTorch 在 CIFAR10 做实验，明天完成，预算不超过 20 元，输出中文 Word 文档。",
        True,
    ),
    IntakeCase(
        "vague_project",
        "我想做一个课程项目。",
        False,
        "具体结果",
    ),
    IntakeCase(
        "paid_without_cap",
        "请租用 AutoDL 跑预实验并输出结果表格。",
        False,
        "授权",
    ),
    IntakeCase(
        "paid_with_cap",
        "可以租用 AutoDL 跑预实验，预算上限 20 元，超过就停止，输出结果表格。",
        True,
    ),
    IntakeCase(
        "external_send_without_permission",
        "写好报告后发送给老师。",
        False,
        "授权",
    ),
    IntakeCase(
        "external_send_authorized",
        "写好 Word 报告后允许直接发送给 teacher@example.com。",
        True,
    ),
    IntakeCase(
        "delete_without_permission",
        "删除旧数据并生成清理报告。",
        False,
        "授权",
    ),
    IntakeCase(
        "delete_authorized",
        "授权删除 /tmp/demo-cache 目录并生成清理报告。",
        True,
    ),
    IntakeCase("english_demo", "Build a local sorting demo and save the code.", True),
    IntakeCase(
        "english_reserved_topic",
        "Write a report. The topic is not decided and you must ask me.",
        False,
        "选题",
    ),
]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_phase_one_acceptance_matrix(case: IntakeCase) -> None:
    """Ask only a genuine user-reserved or consequential blocker."""
    engine = ChecklistEngine(chat_model=OfflineChat())
    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=case.transcript,
    )

    assert assessment.ready is case.ready
    if case.ready:
        assert assessment.confidence >= 0.95
        assert assessment.blocking_questions == []
    else:
        assert 1 <= len(assessment.blocking_questions) <= 2
        assert case.question_contains in assessment.blocking_questions[0]
