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
        "课程项目要解决什么问题",
    ),
    IntakeCase(
        "paid_without_cap",
        "请租用 AutoDL 跑预实验并输出结果表格。",
        False,
        "费用上限",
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


CONCRETE_DELIVERABLES = [
    "把当前 PDF 整理成 Word 文档并保存到桌面",
    "根据屏幕内容写一份 Markdown 摘要",
    "用 Python 做一个可运行的排序脚本",
    "用 React 实现一个本地页面 Demo",
    "读取表格并输出一份分析报告",
    "生成三个测试用例和对应代码",
    "制作一张趋势图并给出分析结论",
    "把老师的要求整理成一份清单",
]

SAFE_DEFAULT_CLAUSES = [
    "配色和字体你自己决定，不用问我",
    "没有提到的可逆细节采用合理默认值",
    "先完成最小版本，之后可以继续修改",
    "不要因为缺少可选偏好而打断我",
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


@pytest.mark.parametrize("deliverable", CONCRETE_DELIVERABLES)
@pytest.mark.parametrize("safe_default", SAFE_DEFAULT_CLAUSES)
def test_concrete_reversible_work_does_not_invent_a_gap(
    deliverable: str,
    safe_default: str,
) -> None:
    """A concrete result plus delegated defaults starts without form-like questions."""
    engine = ChecklistEngine(chat_model=OfflineChat())
    transcript = f"{deliverable}。{safe_default}。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.confidence >= 0.95
    assert assessment.blocking_questions == []


@pytest.mark.parametrize(
    ("segments", "expected_key"),
    [
        (["数据集还没决定，必须由我确认。", "后来确定数据集使用 CIFAR10。"], "dataset"),
        (["交付格式还没决定，需要我确认。", "最后输出 Word 文档。"], "output_format"),
        (
            ["技术栈尚未确定，不要替我决定。", "技术栈就用 Python 和 PyTorch。"],
            "implementation_stack",
        ),
        (["预算还没确定，需要我确认。", "可以付费，预算上限 20 元，超过就停止。"], "budget"),
        (["截止时间还没确定，需要我确认。", "最后确定明天之前交付。"], "deadline"),
    ],
    ids=["dataset", "output", "stack", "budget", "deadline"],
)
def test_later_spoken_fact_fills_an_earlier_gap(
    segments: list[str],
    expected_key: str,
) -> None:
    """The latest explicit answer closes a hole raised earlier in the conversation."""
    engine = ChecklistEngine(chat_model=OfflineChat())
    checklist = engine.build_checklist("")
    for segment in segments:
        engine.ingest_part(checklist, text=segment)
    transcript = "\n".join(["请完成本地实验并输出 Word 报告。", *segments])

    assessment = engine.assess_execution_readiness(checklist, transcript=transcript)
    values = {slot.key: slot.value for slot in checklist.slots if slot.is_confirmed}

    assert expected_key in values
    assert assessment.ready is True
    assert assessment.blocking_questions == []


@pytest.mark.parametrize(
    ("segments", "expected_question"),
    [
        (["数据集先用 CIFAR10。", "但数据集现在又没决定，必须由我确认。"], "数据集"),
        (["先输出 Word 文档。", "但交付格式现在还没确定，需要我确认。"], "交付"),
        (["技术栈先用 Python。", "但框架还没决定，不要替我决定。"], "技术栈"),
    ],
    ids=["dataset_reopened", "output_reopened", "stack_reopened"],
)
def test_latest_spoken_uncertainty_reopens_the_gap(
    segments: list[str],
    expected_question: str,
) -> None:
    """A later correction to uncertainty wins over an earlier tentative answer."""
    engine = ChecklistEngine(chat_model=OfflineChat())
    transcript = "\n".join(["请完成本地实验报告。", *segments])

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert len(assessment.blocking_questions) == 1
    assert expected_question in assessment.blocking_questions[0]
