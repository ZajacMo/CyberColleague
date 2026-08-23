"""Conversation-level acceptance tests for stage-one gap discovery and filling.

These cases intentionally use long, multi-part task briefs.  They verify the
decision trajectory a real colleague should follow instead of matching one
trigger word in one synthetic sentence.
"""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextSource, ReadResult
from cybercolleague.workflow import DeepReader, LiveSession, WorkflowSession
from cybercolleague.workflow.information_checklist import ChecklistEngine, InformationChecklist
from cybercolleague.workflow.live_session import _bounded_intake_transcript


class OfflineChat(ChatModel):
    """Exercise the product-grade deterministic path used during provider errors."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return ""


class StaticChat(ChatModel):
    def __init__(self, response: str) -> None:
        self.response = response

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return self.response


def assess(transcript: str):
    return ChecklistEngine(chat_model=OfflineChat()).assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )


def test_long_course_project_with_filled_requirements_starts_without_a_form() -> None:
    transcript = "\n".join(
        (
            "我要完成数据结构课程大作业，选题是城市公交最短路径可视化。",
            "老师要求实现 Dijkstra 和 A*，并比较两种算法的运行时间。",
            "代码使用 Python，界面做成本地网页，不需要部署。",
            "输入数据使用老师给的 30 个站点样例。",
            "输出包括可运行代码、测试结果和一份中文 Word 报告。",
            "报告需要解释算法、复杂度、实验设计和结论。",
            "学长的项目只参考布局，不复制代码。",
            "热力图使用蓝绿色，其他视觉细节你可以自己决定。",
            "所有操作只在本地完成，不花钱，也不要向外发送。",
            "先交付能运行的第一版，再做美化和补充测试。",
        )
    )

    result = assess(transcript)

    assert result.ready is True
    assert result.confidence >= 0.95
    assert result.blocking_questions == []


def test_conflicting_sources_create_one_evidence_based_hole() -> None:
    transcript = (
        "请做一个课程项目的本地网页 Demo，并附上 Word 报告。"
        "老师要求只能用原生 JavaScript，但学长说必须用 React。"
        "数据、页面结构和交付位置都已经确定，其他细节你决定。"
    )

    result = assess(transcript)

    assert result.ready is False
    assert len(result.blocking_questions) == 1
    assert "原生 JavaScript" in result.blocking_questions[0]
    assert "React" in result.blocking_questions[0]
    assert "哪一项为准" in result.blocking_questions[0]


def test_explicit_zero_budget_closes_the_cost_hole() -> None:
    transcript = (
        "请先做一个预实验，验证数据增强是否能提高小样本分类准确率。"
        "代码就在当前项目，数据使用项目里的 sample 数据集。"
        "不能使用 AutoDL 或任何付费算力，只在我的电脑上跑一个最小样本。"
        "输出实验脚本、结果表格和简短结论，运行超过十分钟就先停。"
    )

    result = assess(transcript)

    assert result.ready is True
    assert result.blocking_questions == []


def test_external_delivery_asks_about_the_actual_boundary() -> None:
    transcript = (
        "读取桌面上的候选人表格，整理成三条招聘摘要。内容完成以后发到招聘群，表格本身不要修改。"
    )

    result = assess(transcript)

    assert result.ready is False
    assert len(result.blocking_questions) == 1
    assert "外部" in result.blocking_questions[0]
    assert "具体目标" in result.blocking_questions[0]
    assert "授权" in result.blocking_questions[0]


def test_two_user_reserved_holes_are_filled_one_natural_turn_at_a_time() -> None:
    first = (
        "我要做一个课程项目并写 Word 报告。"
        "选题还没决定，必须由我确认。技术栈也还没决定，不要替我选。"
    )
    first_result = assess(first)
    assert first_result.blocking_questions == ["请确认这次要采用的选题或方向。"]

    second = f"{first}\n选题就用校园二手交易平台。"
    second_result = assess(second)
    assert second_result.blocking_questions == ["请确认这次要采用的技术栈或框架。"]

    final = f"{second}\n技术栈使用 React 和本地 JSON 文件，先做可运行 Demo。"
    final_result = assess(final)
    assert final_result.ready is True
    assert final_result.blocking_questions == []


def test_multi_artifact_task_does_not_invent_one_form_question_per_output() -> None:
    transcript = (
        "分析当前 CSV 里三种排序算法的耗时。"
        "先生成一个可重复运行的 Python 脚本，再输出一张对比图，"
        "最后把方法、结果和异常值解释写进中文 Word 报告。"
        "不要联网，不改原始数据，所有文件保存到桌面新文件夹。"
    )

    result = assess(transcript)

    assert result.ready is True
    assert result.blocking_questions == []


def test_model_gap_must_name_the_task_evidence_and_missing_decision() -> None:
    engine = ChecklistEngine(
        chat_model=StaticChat(
            '{"ready":false,"confidence":0.91,"inferred_goal":"评估用户反馈方案",'
            '"blocking_gaps":[{"question":"分析时是否允许处理反馈中的手机号，还是先脱敏？",'
            '"evidence":"反馈里包含手机号","missing_decision":"个人信息处理边界",'
            '"why_blocking":"直接处理会暴露个人信息"}]}'
        )
    )

    result = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript="帮我判断当前用户反馈方案是否可行，反馈里包含手机号。",
    )

    assert result.ready is False
    assert result.blocking_questions == ["分析时是否允许处理反馈中的手机号，还是先脱敏？"]


def test_model_cannot_turn_an_evidence_free_gap_into_a_form_question() -> None:
    engine = ChecklistEngine(
        chat_model=StaticChat(
            '{"ready":false,"confidence":0.2,"inferred_goal":"评估当前方案",'
            '"blocking_gaps":[{"question":"请确认希望交付的具体结果。",'
            '"evidence":"","missing_decision":"交付物","why_blocking":""}]}'
        )
    )

    result = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript="帮我判断当前方案是否可行，并说明主要风险。",
    )

    assert result.ready is True
    assert result.blocking_questions == []


def test_long_intake_retains_opening_goal_and_latest_correction() -> None:
    segments = ["我要完成一个图书借阅系统的课程项目，最终交付代码和 Word 报告。"]
    segments.extend(
        f"第 {index} 段补充：功能模块 {index} 按老师材料执行。" for index in range(1, 38)
    )
    segments.append("最后修正：不要部署，使用本地 SQLite，截止时间是下周五。")

    transcript = _bounded_intake_transcript(segments)

    assert "图书借阅系统" in transcript
    assert "本地 SQLite" in transcript
    assert len(transcript.splitlines()) == 39


def test_live_session_asks_only_the_question_not_a_numbered_template() -> None:
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=OfflineChat(),
        checklist_engine=ChecklistEngine(chat_model=OfflineChat()),
    )
    live._active_intake_segments = [
        "我要做一个 Word 报告。",
        "选题还没决定，必须由我确认，其他排版你决定。",
    ]

    reply = live.finalize_live_intake()

    assert reply == "我已经抓住任务主线。还有一个会影响开始的地方：请确认这次要采用的选题或方向。"
    assert "1." not in reply
    assert live.intake_blocking_questions() == ["请确认这次要采用的选题或方向。"]


def test_experiment_starts_round_one_then_discovers_cost_in_round_two(monkeypatch) -> None:
    """Researchable unknowns wait for deep reading; new spending does not."""
    first_round = assess(
        "请复现当前论文的基线，比较我们的改动是否提高准确率。"
        "代码、数据和评价指标都以论文仓库为准，最后输出脚本、结果表和结论。"
    )
    assert first_round.ready is True

    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text=(
                "仓库 README 说明：完整基线必须租用 AutoDL A100 运行，"
                "预计三小时；文档没有费用上限，也没有付费授权。"
            ),
            ok=True,
        ),
    )
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="基线运行说明",
        uri_or_path="/tmp/baseline-readme.md",
        content="",
    )

    deep_result = DeepReader(chat_model=OfflineChat()).study_item(
        item,
        goal=first_round.inferred_goal,
    )

    assert len(deep_result.questions) == 1
    assert "预算上限" in deep_result.questions[0]


def test_deep_reading_quotes_a_conflict_discovered_inside_material(monkeypatch) -> None:
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="老师规定最终只能交 PDF，但课程平台要求必须上传 Word 文档。",
            ok=True,
        ),
    )
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="课程交付规则",
        uri_or_path="/tmp/rules.docx",
        content="",
    )

    result = DeepReader(chat_model=OfflineChat()).study_item(item, goal="完成课程报告")

    assert len(result.questions) == 1
    assert "PDF" in result.questions[0]
    assert "Word" in result.questions[0]
    assert "哪一项为准" in result.questions[0]
