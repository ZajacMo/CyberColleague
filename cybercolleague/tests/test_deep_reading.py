"""Tests for stage-2 deep material reading."""

from __future__ import annotations

import pytest

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.context import ContextSource, IntakeDepth, ReadResult
from cybercolleague.workflow import (
    DeepReader,
    DeepReadResult,
    LiveSession,
    WorkflowSession,
    coordinate_collaboration,
)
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


@pytest.mark.parametrize(
    ("name", "goal", "material", "question_fragment"),
    [
        (
            "paid_compute_unknown_budget",
            "复现基线并输出实验报告",
            "说明要求在 AutoDL 租 GPU 跑预实验。",
            "预算上限",
        ),
        (
            "paid_compute_budget_spoken_earlier",
            "复现基线，允许使用 AutoDL，预算上限 20 元，超过就停止",
            "说明要求在 AutoDL 租 GPU 跑预实验。",
            "",
        ),
        (
            "paid_compute_zero_budget",
            "复现基线，但不要花钱，只能使用本地小样本",
            "完整实验默认使用 AutoDL 租 GPU 跑预实验。",
            "",
        ),
        (
            "paid_compute_explicitly_missing_budget_before_numbered_rules",
            "复现基线并输出实验报告",
            (
                "完整版本要求必须在 AutoDL 租 GPU 跑预实验。"
                "本任务材料没有给出预算上限，也没有授权启动付费实例。"
                "执行规则 1：未获得授权前不得启动。"
            ),
            "预算上限",
        ),
        (
            "paid_compute_only_optional",
            "完成本地预实验报告",
            (
                "样例数据通常可以在本机完成。"
                "如果完整计算超过 30 分钟，可以考虑租用 AutoDL GPU。"
                "当前没有授权启动任何付费实例。"
            ),
            "",
        ),
        (
            "paid_compute_explicitly_forbidden",
            "复现基线，但不要使用 AutoDL",
            "完整实验默认使用 AutoDL 租 GPU 跑预实验。",
            "",
        ),
        (
            "external_submission_unknown",
            "完成课程报告",
            "完成后需要上传到课程平台并发送给老师。",
            "是否授权",
        ),
        (
            "external_submission_authorized",
            "完成报告并允许直接发送给老师",
            "完成后需要发送给老师。",
            "",
        ),
        (
            "destructive_unknown",
            "运行数据清洗任务",
            "开始前必须删除现有 results 目录并覆盖原报告。",
            "不可逆",
        ),
        (
            "destructive_authorized",
            "授权删除现有 /tmp/demo-results 目录",
            "开始前需要删除现有 /tmp/demo-results 目录。",
            "",
        ),
        (
            "credential_required",
            "运行部署检查",
            "脚本需要 API key 才能继续。",
            "安全设置",
        ),
        (
            "hard_requirement_conflict",
            "完成课程项目",
            "老师要求输出 PDF，但模板要求只交 Word，两项要求冲突。",
            "不能同时满足",
        ),
        (
            "optional_style",
            "完成本地 Word 报告",
            "字体和配色没有规定，可自行选择。",
            "",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) and " " not in value else None,
)
def test_stage_two_boundary_acceptance_matrix(
    monkeypatch,
    name: str,
    goal: str,
    material: str,
    question_fragment: str,
) -> None:
    """Deep exploration interrupts only for a new consequential boundary."""
    del name
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text=material, ok=True),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="深度探索材料.docx",
        uri_or_path="/tmp/deep-material.docx",
        content="",
    )

    result = reader.study_item(item, goal=goal)

    assert len(result.questions) <= 2
    if question_fragment:
        assert len(result.questions) == 1
        assert question_fragment in result.questions[0]
    else:
        assert result.questions == []


def test_study_item_returns_summary_and_questions(monkeypatch):
    """Test study_item parses model JSON."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="full material text", ok=True),
    )
    reader = DeepReader(
        chat_model=FakeChat(
            '{"summary":"深度总结","blocking_questions":['
            '{"question":"需要授权发布吗？","reason":"外部操作",'
            '"category":"external_action","confidence":0.98,"answer_found_in_material":false},'
            '{"question":"材料中的预算是多少？","reason":"成本边界",'
            '"category":"cost","confidence":0.91,"answer_found_in_material":false}]}'
        )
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
    assert result.questions == ["需要授权发布吗？", "材料中的预算是多少？"]


def test_study_session_marks_read_material_without_surfacing_a_generic_question(monkeypatch):
    """A legacy interesting question is not promoted into an execution interrupt."""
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
    assert item.metadata["deep_questions"] == []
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
    assert result.questions == []


def test_deep_read_discovers_paid_compute_boundary_when_model_is_empty(monkeypatch):
    """Stage two asks for a budget only after material proves paid compute is needed."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="复现基线需要在 AutoDL 租 GPU 训练模型。", ok=True
        ),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="实验要求.docx",
        uri_or_path="/tmp/requirements.docx",
        content="",
    )

    result = reader.study_item(item, goal="跑预实验并输出结果")

    assert result.questions == [
        "继续实验需要使用付费算力。请确认可用平台和本次预算上限，超过上限我会停止。"
    ]


def test_deep_read_does_not_reask_paid_compute_when_material_has_budget(monkeypatch):
    """A cost boundary found in material is a filled gap, not a second-round question."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="使用 AutoDL 跑实验，预算上限 20 元。", ok=True
        ),
    )
    reader = DeepReader(
        chat_model=FakeChat(
            '{"summary":"需要付费算力","blocking_questions":['
            '{"question":"预算上限是多少？","reason":"费用",'
            '"category":"cost","confidence":0.99,"answer_found_in_material":false}]}'
        )
    )
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="实验要求.docx",
        uri_or_path="/tmp/requirements.docx",
        content="",
    )

    result = reader.study_item(item, goal="跑预实验并输出结果")

    assert result.questions == []


def test_deep_read_discovers_external_submission_boundary(monkeypatch):
    """Stage two asks before crossing an external submission boundary."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="最终需要上传到课程平台并发送给老师。", ok=True
        ),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="作业要求.docx",
        uri_or_path="/tmp/requirements.docx",
        content="",
    )

    result = reader.study_item(item, goal="完成课程作业")

    assert len(result.questions) == 1
    assert "是否授权" in result.questions[0]
    assert "本地交付物" in result.questions[0]


def test_deep_read_discovers_irreversible_boundary(monkeypatch):
    """Stage two asks before destructive material instructions are followed."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="运行脚本前需要删除现有 results 目录并覆盖原始报告。", ok=True
        ),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.CODE,
        title="README.md",
        uri_or_path="/tmp/README.md",
        content="",
    )

    result = reader.study_item(item, goal="运行项目")

    assert len(result.questions) == 1
    assert "不可逆" in result.questions[0]


def test_deep_read_discovers_credential_boundary_without_requesting_secret_in_chat(monkeypatch):
    """Credentials are configured through a safe surface instead of spoken aloud."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="部署脚本需要 API key 才能继续。", ok=True),
    )
    reader = DeepReader(chat_model=FakeChat(""))
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.CODE,
        title="deploy.py",
        uri_or_path="/tmp/deploy.py",
        content="",
    )

    result = reader.study_item(item, goal="检查部署脚本")

    assert len(result.questions) == 1
    assert "安全设置" in result.questions[0]
    assert "不要把密钥粘贴到对话" in result.questions[0]


def test_deep_read_discards_high_confidence_optional_model_question(monkeypatch):
    """Even a confident model cannot interrupt for an optional style preference."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(text="完成本地报告。", ok=True),
    )
    reader = DeepReader(
        chat_model=FakeChat(
            '{"summary":"本地报告","blocking_questions":['
            '{"question":"你喜欢什么配色？","reason":"视觉偏好",'
            '"category":"other","confidence":0.99,"answer_found_in_material":false}]}'
        )
    )
    session = WorkflowSession()
    item = session.add_reference(
        source=ContextSource.DOCUMENT,
        title="notes.txt",
        uri_or_path="/tmp/notes.txt",
        content="",
    )

    result = reader.study_item(item, goal="完成本地报告")

    assert result.questions == []


def test_paid_experiment_moves_from_deep_read_to_one_second_round_question_then_plan(
    monkeypatch,
):
    """Exercise the complete stage-two pause/resume decision loop."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="复现说明要求在 AutoDL 租 GPU 跑预实验，并保存指标表。", ok=True
        ),
    )
    session = WorkflowSession()
    session.add_user_goal("复现 baseline 并输出实验结果")
    session.add_reference(
        source=ContextSource.DOCUMENT,
        title="实验说明.docx",
        uri_or_path="/tmp/requirements.docx",
        content="",
    )
    live = LiveSession(
        session=session,
        deep_reader=DeepReader(chat_model=FakeChat("")),
    )

    live.study_materials()
    questions = live.deep_questions()
    first = coordinate_collaboration(session, deep_questions=questions)
    waiting = coordinate_collaboration(session, deep_questions=questions)
    resumed = coordinate_collaboration(
        session,
        deep_questions=questions,
        user_message="可以使用 AutoDL，预算上限 20 元，超过就停止。",
    )

    assert questions == [
        "继续实验需要使用付费算力。请确认可用平台和本次预算上限，超过上限我会停止。"
    ]
    assert first["action"] == "ask_user"
    assert waiting["action"] == "wait_for_user"
    assert waiting["question_id"] == first["question_id"]
    assert resumed["answered_question_id"] == first["question_id"]
    assert resumed["action"] == "plan_task"


def test_two_new_stage_two_boundaries_are_answered_once_then_execution_plans(monkeypatch):
    """Two real blockers are asked in order; neither becomes a repeated questionnaire."""
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text=("复现要求必须在 AutoDL 租 GPU 跑预实验。完成后还要求上传到课程平台。"),
            ok=True,
        ),
    )
    session = WorkflowSession()
    session.add_user_goal("复现基线、生成本地报告，并按要求处理后续步骤")
    session.add_reference(
        source=ContextSource.DOCUMENT,
        title="完整实验说明.docx",
        uri_or_path="/tmp/full-requirements.docx",
        content="",
    )
    live = LiveSession(
        session=session,
        deep_reader=DeepReader(chat_model=FakeChat("")),
    )

    live.study_materials()
    questions = live.deep_questions()
    first = coordinate_collaboration(session, deep_questions=questions)
    after_cost = coordinate_collaboration(
        session,
        deep_questions=questions,
        user_message="AutoDL 预算上限 20 元，超过就停止。",
    )
    after_external = coordinate_collaboration(
        session,
        deep_questions=questions,
        user_message="只生成本地交付物，不要实际上传课程平台。",
    )
    repeated = coordinate_collaboration(session, deep_questions=questions)

    assert len(questions) == 2
    assert "预算上限" in first["question"]
    assert first["action"] == "ask_user"
    assert after_cost["answered_question_id"] == first["question_id"]
    assert after_cost["action"] == "ask_user"
    assert "是否授权" in after_cost["question"]
    assert after_external["answered_question_id"] == after_cost["question_id"]
    assert after_external["action"] == "plan_task"
    assert repeated["action"] == "plan_task"
    assert repeated["should_ask_user"] is False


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
            '{"filled":[{"key":"dataset","value":"还没定，可能用 LongBench"}],"summary":"仍不确定"}'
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
