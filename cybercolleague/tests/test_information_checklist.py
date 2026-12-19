"""Tests for rolling information checklist intake."""

from __future__ import annotations

import pytest

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.workflow import LiveSession, WorkflowSession
from cybercolleague.workflow.information_checklist import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    SlotStatus,
)


class FakeChat(ChatModel):
    """Return queued responses while recording calls."""

    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Record the call and return the next fake response."""
        self.calls.append((list(messages), system))
        if not self.responses:
            return ""
        return self.responses.pop(0)


def test_hedged_value_is_not_filled():
    """Test a slot the user is uncertain about stays empty for asking."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"dataset","value":"还没定，可能用 LongBench"}],'
            '"summary":"用户在考虑数据集"}'
        )
    )
    checklist = InformationChecklist(
        goal="g", slots=[InfoSlot(key="dataset", description="Which dataset?")]
    )

    engine.ingest_part(checklist, text="数据集我还没定，可能用 LongBench")

    # Uncertain value -> slot marked PARTIAL instead of fully confirmed.
    assert checklist.slots[0].status == SlotStatus.PARTIAL
    assert checklist.missing()


def test_definite_value_is_filled():
    """Test a clear, specific answer fills the slot."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"base_model","value":"Qwen3-30B-A3B"}],"summary":"基座确定"}'
        )
    )
    checklist = InformationChecklist(
        goal="g", slots=[InfoSlot(key="base_model", description="Which base model?")]
    )

    engine.ingest_part(checklist, text="基座就用 Qwen3-30B-A3B")

    assert checklist.slots[0].status == SlotStatus.CONFIRMED
    assert checklist.slots[0].value == "Qwen3-30B-A3B"
    assert len(checklist.slots[0].sources) == 1
    assert checklist.slots[0].sources[0].text == "intake segment"


def test_build_checklist_starts_with_goal_only():
    """build_checklist starts empty with only the goal slot pre-filled."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    checklist = engine.build_checklist("Compare model results")
    assert checklist.goal == "Compare model results"
    assert [slot.key for slot in checklist.slots] == ["goal"]
    assert checklist.slots[0].status == SlotStatus.CONFIRMED


def test_build_checklist_with_empty_goal_keeps_discoverable_goal_slot():
    """Direct voice intake can discover a goal without a prior chat message."""
    checklist = ChecklistEngine(chat_model=FakeChat("")).build_checklist("")
    assert checklist.goal == ""
    assert [slot.key for slot in checklist.slots] == ["goal"]
    assert checklist.slots[0].status == SlotStatus.UNKNOWN
    assert checklist.missing() == checklist.slots


def test_slots_are_discovered_during_ingest():
    """ingest_part discovers new slots from segment content and fills existing ones."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"goal","value":"Build a data structure visualizer"}],'
            '"discovered":[{"key":"language","description":"用什么编程语言？"},'
            '{"key":"framework","description":"前端用什么框架？"}],'
            '"summary":"Using Python for data structures"}'
        )
    )
    checklist = InformationChecklist(
        goal="Build something",
        slots=[InfoSlot(key="goal", description="Goal?", status=SlotStatus.UNKNOWN)],
    )
    engine.ingest_part(checklist, text="用 Python 做数据结构可视化大作业")
    assert checklist.slots[0].status == SlotStatus.CONFIRMED
    assert checklist.slots[0].value == "Build a data structure visualizer"
    keys = [slot.key for slot in checklist.slots]
    assert "language" in keys
    assert "framework" in keys
    assert [slot.status for slot in checklist.slots if slot.key == "language"] == [
        SlotStatus.UNKNOWN
    ]


def test_simple_reversible_task_is_ready_without_generic_questions():
    """A disobedient model cannot turn a clear local demo into a questionnaire."""
    chat = FakeChat(
        '{"ready":false,"confidence":0.2,"inferred_goal":"",'
        '"blocking_questions":["What is the current state or starting point?"]}'
    )
    engine = ChecklistEngine(chat_model=chat)
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="goal", description="Goal"),
            InfoSlot(key="current_state", description="What is the current state?"),
            InfoSlot(key="constraint", description="What constraints apply?"),
            InfoSlot(key="reference", description="What references should be used?"),
        ]
    )

    assessment = engine.assess_execution_readiness(
        checklist,
        transcript="帮我做一个最简单的排序算法 Demo，保存到桌面。",
    )

    assert assessment.ready is True
    assert assessment.confidence >= 0.95
    assert assessment.blocking_questions == []
    assert chat.calls == []


def test_word_delivery_and_requested_titles_are_not_asked_for_again():
    """Word output stated during intake fills the hole even when the model is offline."""
    chat = FakeChat("")
    engine = ChecklistEngine(chat_model=chat)
    checklist = InformationChecklist(
        slots=[InfoSlot(key="goal", description="这项任务最终需要交付什么结果？")]
    )
    transcript = "把屏幕左边置顶的四个小标题识别并记录下来，最终输出一个 Word 文档到我的桌面。"

    engine.ingest_part(checklist, text=transcript)
    assessment = engine.assess_execution_readiness(checklist, transcript=transcript)

    output_format = next(slot for slot in checklist.slots if slot.key == "output_format")
    assert output_format.is_confirmed
    assert output_format.value == "Word 文档"
    assert assessment.ready is True
    assert assessment.confidence >= 0.95
    assert assessment.blocking_questions == []


def test_model_cannot_reask_an_output_already_named_in_the_transcript():
    """A stale model blocker is removed when the user's own words already answer it."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":false,"confidence":0.2,"inferred_goal":"生成并发送文档",'
            '"blocking_questions":["请确认希望交付的具体结果。"]}'
        )
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="生成并发送文档", slots=[]),
        transcript="把四个标题写进 Word 文档，然后发送给导师。",
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == [
        "这一步会把内容发送、发布或部署到外部。请确认具体目标，并授权我实际提交；确认前我只生成本地成果。"
    ]


def test_first_round_asks_only_the_user_reserved_topic_choice():
    """A concrete artifact cannot hide a decision the user explicitly left open."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="完成数据结构课程报告", slots=[]),
        transcript=(
            "请写一份 Word 文档，总结老师发的课程要求。"
            "选题还没决定，必须由我确认，不要替我选。其他样式你直接决定。"
        ),
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == ["请确认这次要采用的选题或方向。"]


def test_first_round_does_not_reask_facts_already_spoken():
    """The authoritative transcript fills common gap categories, not only output format."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":false,"confidence":0.4,"inferred_goal":"做实验报告",'
            '"blocking_questions":['
            '"请确认输出语言和技术栈。",'
            '"请确认数据集、截止时间和预算。"]}'
        )
    )
    transcript = (
        "用 Python 和 PyTorch 在 CIFAR10 数据集做一个最小实验，"
        "用简体中文写成 Word 文档，明天之前完成，预算不超过 20 元。"
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="做最小实验并写报告", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.confidence >= 0.95
    assert assessment.blocking_questions == []


def test_explicit_paid_budget_and_permission_does_not_get_asked_twice():
    """A narrow paid-compute authorization is already a filled cost boundary."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="跑一个最小训练实验", slots=[]),
        transcript="可以租用 AutoDL 跑实验，预算上限 20 元，超过就停止并问我。输出实验结果表格。",
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_first_round_extracts_high_confidence_spoken_facts_without_model():
    """Offline intake still records facts needed to suppress stale questions."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    checklist = InformationChecklist(goal="实验报告", slots=[])

    engine.ingest_part(
        checklist,
        text=(
            "使用 Python 和 PyTorch，数据集用 CIFAR10，明天之前完成，"
            "预算最多 20 元，用简体中文输出 Word 文档。"
        ),
    )

    values = {slot.key: slot.value for slot in checklist.slots}
    assert values["output_format"] == "Word 文档"
    assert values["response_language"] == "简体中文"
    assert "Python" in values["implementation_stack"]
    assert "PyTorch" in values["implementation_stack"]
    assert values["deadline"]
    assert values["budget"]
    assert values["dataset"] == "CIFAR10"


def test_vague_project_intent_is_not_short_circuited_as_ready():
    """A generic model menu is replaced by a question grounded in this project."""
    chat = FakeChat(
        '{"ready":false,"confidence":0.6,"inferred_goal":"完成课程项目",'
        '"blocking_questions":["你希望我先交付 Demo、草稿还是分析方案？"]}'
    )
    engine = ChecklistEngine(chat_model=chat)

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="完成课程项目", slots=[]),
        transcript="我想做一个课程项目。",
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == [
        "这个课程项目要解决什么问题，老师要求第一版做到什么程度？"
    ]
    assert len(chat.calls) == 1


def test_vague_project_intent_stays_blocked_when_model_is_unavailable():
    """A saved but vague goal is not enough for a 95-percent offline handoff."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="完成课程项目", slots=[]),
        transcript="我想做一个课程项目。",
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.blocking_questions == [
        "这个课程项目要解决什么问题，老师要求第一版做到什么程度？"
    ]


def test_greeting_only_asks_for_the_actual_task_without_a_deliverable_menu():
    """Conversation-management speech is not mistaken for the user's goal."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="Hallo。请听我说话吧。", slots=[]),
        transcript="Hallo。请听我说话吧。",
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == ""
    assert assessment.blocking_questions == ["你希望我现在具体处理哪件事？"]


def test_format_without_content_asks_what_belongs_in_that_artifact():
    """Naming Word fills the format gap; the only remaining gap is its content."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="输出一个 Word 文档", slots=[]),
        transcript="输出一个 Word 文档。",
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == "输出一个 Word 文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]
    assert all("具体结果" not in question for question in assessment.blocking_questions)


def test_bilingual_greeting_does_not_fill_word_content_gap():
    """ASCII punctuation after an English greeting must not become task content."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "Hallo. 请听我说话吧。 输出一个 Word 文档。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="Hallo", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == "输出一个 Word 文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_spoken_addressee_does_not_become_word_content():
    """Match the exact imperative phrasing emitted by the real ASR pipeline."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "你好,请听我说话。你输出一个Word文档保存到桌面,格式你自己决定。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == "你输出一个Word文档保存到桌面,格式你自己决定"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_assignment_framing_and_end_marker_do_not_become_word_content():
    """Match the exact three valid segments from the latest real-device round."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = (
        "你能听见我说话吧？我现在派给你一个任务。派给你一个任务就是输出一个Word文档。结束。"
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.inferred_goal == "输出一个Word文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_current_real_device_task_frame_and_destination_do_not_become_content():
    """Match the latest trace while protecting the general semantic rule."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "你好！我现在给你派一个任务。这个任务就是你在桌面输出一个Word文档。结束。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.inferred_goal == "你在桌面输出一个Word文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_fresh_task_cannot_resolve_a_reference_to_an_earlier_conversation():
    """A captured screen is not proof that “刚才那个方案” has been identified."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "把我刚刚说的那个方案整理成一份文档放在桌面。"
    checklist = InformationChecklist(
        goal="",
        slots=[
            InfoSlot(
                key="reference",
                description="reference",
                status=SlotStatus.CONFIRMED,
                value="[screen/reference captured]",
            )
        ],
    )

    assessment = engine.assess_execution_readiness(checklist, transcript=transcript)

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.blocking_questions == [
        "你说的“那个方案”在这轮新任务里还没有具体内容。请直接说明内容，或者打开对应材料。"
    ]


def test_fresh_task_rejects_a_possessive_reference_without_demonstrative():
    """“我刚刚的方案” is just as unresolved as “刚刚说的那个方案”."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript="把我刚刚的方案输出一个文档放在桌面。",
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.blocking_questions == [
        "你说的“方案”在这轮新任务里还没有具体内容。请直接说明内容，或者打开对应材料。"
    ]


def test_current_open_material_is_not_mistaken_for_an_unresolved_prior_reference():
    """A user can intentionally ground the task in material visible right now."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "把当前打开的课程要求整理成一份 Word 文档放在桌面。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_later_clarification_fills_an_unresolved_prior_reference():
    engine = ChecklistEngine(chat_model=FakeChat(""))
    checklist = engine.build_checklist_local("")

    assessment = engine.assess_execution_readiness(
        checklist,
        transcript=(
            "把我刚刚说的那个方案整理成一份文档放到桌面。\n"
            "我说的那个方案就是把我所说的所有内容整理到 Word 文档里面。"
        ),
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_vague_follow_up_does_not_fill_an_unresolved_prior_reference():
    engine = ChecklistEngine(chat_model=FakeChat(""))
    checklist = engine.build_checklist_local("")

    assessment = engine.assess_execution_readiness(
        checklist,
        transcript="把我刚刚说的那个方案整理成文档。\n那个方案就是之前的。",
    )

    assert assessment.ready is False
    assert len(assessment.blocking_questions) == 1
    assert "那个方案" in assessment.blocking_questions[0]


@pytest.mark.parametrize(
    ("transcript", "question_fragment"),
    [
        ("这个任务就是在桌面生成一个 PDF 文件。", "PDF 文件需要包含哪些内容"),
        ("这项任务是给我制作一份 PowerPoint。", "演示文稿要讲什么主题"),
        ("本次任务要求在桌面创建一个 Excel 表格。", "表格需要记录哪些数据"),
        ("Your task is to create a Markdown document on the desktop.", "content"),
    ],
)
def test_task_frames_actions_formats_and_destinations_never_count_as_subjects(
    transcript: str,
    question_fragment: str,
):
    """The gap detector generalizes across formats and both intake languages."""
    assessment = ChecklistEngine(chat_model=FakeChat("")).assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert question_fragment.lower() in assessment.blocking_questions[0].lower()


@pytest.mark.parametrize(
    "transcript",
    [
        "这个任务就是把老师的课程要求整理成 Word 文档并保存到桌面。",
        "这项任务是制作一份面向新生介绍实验室的 PowerPoint。",
        "本次任务要求创建一个记录姓名、学号和成绩的 Excel 表格。",
        "Your task is to create a Markdown summary of today's design review.",
    ],
)
def test_task_frames_preserve_real_artifact_subjects(transcript: str):
    """Removing instruction scaffolding must not erase actual content."""
    assessment = ChecklistEngine(chat_model=FakeChat("")).assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_opening_chatter_and_cross_language_asr_noise_do_not_fill_word_content():
    """Match the four segments captured in the second real-device regression."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = (
        "您要请理解我现在说的话。\n。\n你现在在我桌面输出一个Word文档。\n네, 유정우 졸대야."
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == "你现在在我桌面输出一个Word文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_possessive_pronoun_still_counts_as_real_word_content():
    """Removing an imperative addressee must not erase a genuine subject."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "把你的课程要求整理成 Word 文档，保存到桌面。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_unpunctuated_opening_chatter_does_not_fill_word_content_gap():
    """STT may join greetings and the assignment into one sentence."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "Hallo 请听我说话吧 输出一个 Word 文档。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_intake_feedback_does_not_answer_the_pending_word_content_gap():
    """A correction about question quality is not content for the requested Word file."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = (
        "Hallo. 请听我说话吧。 输出一个 Word 文档。 我觉得还是有 bug 的，尤其是第一轮提问这里。"
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="输出一个 Word 文档", slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert assessment.inferred_goal == "输出一个 Word 文档"
    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_explicit_bug_fix_assignment_is_not_discarded_as_intake_feedback():
    """An actual request to repair question logic remains valid task content."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "请修复第一轮提问的 bug，并把测试结果整理成 Word 文档。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


@pytest.mark.parametrize(
    ("transcript", "expected_question_fragment"),
    [
        ("输出一个 Word 文档，保存到桌面。", "Word 文档需要整理或记录哪些内容"),
        ("输出一个 Word 文档，格式你自己决定。", "Word 文档需要整理或记录哪些内容"),
        ("生成一个 PDF，不要太长。", "PDF 文件需要包含哪些内容"),
        ("制作一份 PowerPoint。", "演示文稿要讲什么主题"),
        ("做一个 Excel 表格，用中文。", "表格需要记录哪些数据或字段"),
        ("帮我跑一个预实验。", "实验要验证什么想法"),
        ("我想做数据结构课程大作业。", "课程项目要解决什么问题"),
    ],
)
def test_first_round_gap_is_specific_to_the_spoken_task(
    transcript: str,
    expected_question_fragment: str,
):
    """Offline guardrails ask the next executable fact, not a fixed form field."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is False
    assert len(assessment.blocking_questions) == 1
    assert expected_question_fragment in assessment.blocking_questions[0]


def test_experiment_with_a_real_hypothesis_can_start_research_without_first_round_form():
    """A colleague can research first and defer cost/runtime decisions to round two."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "帮我跑一个预实验，验证注意力机制是否能提高分类准确率。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_format_and_content_are_ready_without_reasking_either_fact():
    """A complete artifact request starts instead of exposing a checklist field."""
    engine = ChecklistEngine(chat_model=FakeChat(""))
    transcript = "把老师发的作业要求整理成 Word 文档，保存到桌面。"

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal=transcript, slots=[]),
        transcript=transcript,
    )

    assert assessment.ready is True
    assert assessment.blocking_questions == []


def test_contextual_model_question_is_kept_when_it_names_the_task_gap():
    """Dynamic model reasoning remains primary when it asks a grounded question."""
    chat = FakeChat(
        '{"ready":false,"confidence":0.4,"inferred_goal":"完成课程项目",'
        '"blocking_questions":["老师给这个课程项目规定了什么选题或功能范围？"]}'
    )
    engine = ChecklistEngine(chat_model=chat)

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="完成课程项目", slots=[]),
        transcript="我想做一个课程项目。",
    )

    assert assessment.blocking_questions == ["老师给这个课程项目规定了什么选题或功能范围？"]


def test_generic_model_question_is_replaced_by_the_contextual_gap():
    """A provider response cannot revive the fixed deliverable questionnaire."""
    chat = FakeChat(
        '{"ready":false,"confidence":0.4,"inferred_goal":"输出 Word 文档",'
        '"blocking_questions":["为了让我开始，请确认希望交付的具体结果。"]}'
    )
    engine = ChecklistEngine(chat_model=chat)

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="输出 Word 文档", slots=[]),
        transcript="输出一个 Word 文档。",
    )

    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_optional_model_question_cannot_displace_the_real_content_gap():
    """A specific-sounding location question is still optional when content is unknown."""
    chat = FakeChat(
        '{"ready":false,"confidence":0.4,"inferred_goal":"输出 Word 文档",'
        '"blocking_questions":["这个 Word 文档希望保存到哪个文件夹？"]}'
    )
    engine = ChecklistEngine(chat_model=chat)

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="输出 Word 文档", slots=[]),
        transcript="输出一个 Word 文档。",
    )

    assert assessment.blocking_questions == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_consequential_task_is_not_ready_when_model_is_unavailable():
    """Offline fallback must request explicit authorization for consequential work."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="删除生产环境旧数据", slots=[]),
        transcript="就按刚才说的做。",
    )

    assert assessment.ready is False
    assert assessment.confidence == 0.0
    assert assessment.inferred_goal == "删除生产环境旧数据"
    assert assessment.blocking_questions == [
        "这一步会接触密钥或生产环境。请确认允许操作的具体范围；确认前我不会执行。"
    ]


def test_consequential_task_cannot_be_auto_approved_by_model():
    """A model claiming ready cannot bypass the deterministic permission gate."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":true,"confidence":0.99,"inferred_goal":"发布网站","blocking_questions":[]}'
        )
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="发布网站", slots=[]),
        transcript="请把这个网站发布到生产环境。",
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == [
        "这一步会把内容发送、发布或部署到外部。请确认具体目标，并授权我实际提交；确认前我只生成本地成果。"
    ]


def test_unknown_english_blocker_for_chinese_intake_is_not_silently_dropped():
    """An untranslated blocker degrades to a local Chinese question, never ready."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":false,"confidence":0.4,"inferred_goal":"清理生产数据库",'
            '"blocking_questions":["Which production database should be deleted?"]}'
        )
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="清理生产数据库", slots=[]),
        transcript="帮我删除生产数据库中的旧记录。",
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == [
        "这一步会删除、清空或覆盖现有内容。请确认具体对象，并授权我执行这个不可逆操作。"
    ]
    assert all("Which" not in question for question in assessment.blocking_questions)


def test_unknown_english_blocker_degrades_to_chinese_for_benign_intake():
    """A non-template English question stays blocking without leaking English."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":false,"confidence":0.4,"inferred_goal":"处理数据",'
            '"blocking_questions":["Which dataset should be processed?"]}'
        )
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(goal="处理数据", slots=[]),
        transcript="请帮我处理这份数据。",
    )

    assert assessment.ready is False
    assert assessment.blocking_questions == ["这次实验或分析要使用哪个数据集？"]


def test_live_intake_rejects_leaked_internal_questionnaire_reply():
    """The visible final turn falls back safely when a model leaks templates."""
    chat = FakeChat(
        "<think>Analyze User Input and System Prompt</think>\n可以开始。需要我现在生成文件吗？"
    )
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
    )
    live.start_task_local("生成一个简单排序 Demo")
    live._active_intake_segments = ["帮我生成一个简单排序 Demo，先给最小版本。"]

    reply = live.finalize_live_intake()

    assert reply == "我已经理解刚才的信息，开始所需内容已经足够。我现在直接开始。"
    assert "What outcome" not in reply


def test_chinese_intake_never_surfaces_english_template_questions():
    """Even a disobedient model cannot leak old English form questions."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"ready":false,"confidence":0.7,"inferred_goal":"部署项目",'
            '"blocking_questions":['
            '"What is the current state or starting point?",'
            '"What constraints, requirements, or limits apply?",'
            '"What files, images, links, or references should be used?"]}'
        )
    )

    assessment = engine.assess_execution_readiness(
        InformationChecklist(slots=[]),
        transcript="请帮我部署这个项目。",
    )

    assert assessment.ready is False
    assert len(assessment.blocking_questions) == 1
    assert all(
        any("\u3400" <= char <= "\u9fff" for char in question)
        for question in assessment.blocking_questions
    )


def test_confirmed_goal_delta_updates_checklist_goal():
    """The canonical goal follows the goal slot learned from direct speech."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"goal","value":"完成数据结构课程 Demo"}],'
            '"discovered":[],"summary":"目标已确定"}'
        )
    )
    checklist = engine.build_checklist("")

    engine.ingest_part(checklist, text="帮我完成数据结构课程 Demo")

    assert checklist.goal == "完成数据结构课程 Demo"


def test_ingest_part_fills_slots_and_summarizes():
    """Test segment JSON updates matching slots and appends summary."""
    checklist = InformationChecklist(
        goal="Compare",
        slots=[
            InfoSlot(key="dataset", description="Which dataset?"),
            InfoSlot(key="baseline", description="Which baseline?"),
        ],
    )
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"dataset","value":"Use ImageNet"}],'
            '"summary":"The user named the dataset."}'
        )
    )

    updated = engine.ingest_part(checklist, text="Dataset is ImageNet")

    assert updated.slots[0].status == SlotStatus.CONFIRMED
    assert updated.slots[0].value == "Use ImageNet"
    assert updated.slots[1].is_empty
    assert updated.summaries == ["The user named the dataset."]


def test_ingest_part_parse_failure_uses_summary_fallback():
    """Test bad model output never raises and stores a truncated segment summary."""
    checklist = InformationChecklist(goal="Compare", slots=[])
    engine = ChecklistEngine(chat_model=FakeChat("not json"))

    updated = engine.ingest_part(checklist, text="  This is the raw explanation.  ")

    assert updated.summaries == ["This is the raw explanation."]


def test_missing_and_filled_split_slots():
    """Test checklist helpers separate filled and missing slots."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="a", description="A", status=SlotStatus.FILLED, value="done"),
            InfoSlot(key="b", description="B"),
        ]
    )

    assert [slot.key for slot in checklist.filled()] == ["a"]
    assert [slot.key for slot in checklist.missing()] == ["b"]


def test_missing_questions_only_for_empty_slots():
    """Test generated questions are returned only when slots remain empty."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="a", description="A", status=SlotStatus.FILLED, value="done"),
            InfoSlot(key="b", description="B"),
        ]
    )
    engine = ChecklistEngine(chat_model=FakeChat('{"questions":["What is B?"]}'))

    assert engine.missing_questions(checklist) == ["What is B?"]

    checklist.slots[1].status = SlotStatus.FILLED
    checklist.slots[1].value = "done"
    assert engine.missing_questions(checklist) == []


def test_missing_questions_falls_back_to_descriptions():
    """Test empty model output turns missing slot descriptions into questions."""
    checklist = InformationChecklist(slots=[InfoSlot(key="dataset", description="Which dataset")])

    questions = ChecklistEngine(chat_model=FakeChat("")).missing_questions(checklist)

    assert questions == ["Which dataset?"]


def test_local_missing_questions_never_calls_the_model():
    """Test coordinator-safe questions are deterministic and offline."""
    chat = FakeChat('{"questions":["model question"]}')
    checklist = InformationChecklist(
        slots=[InfoSlot(key="input", description="Which input format")]
    )

    questions = ChecklistEngine(chat_model=chat).missing_questions_local(checklist)

    assert questions == ["Which input format?"]
    assert chat.calls == []


def test_local_checklist_build_never_calls_the_model():
    """build_checklist_local starts with goal only, uses no model calls."""
    chat = FakeChat('{"slots":[{"key":"remote","description":"Remote"}]}')
    checklist = ChecklistEngine(chat_model=chat).build_checklist_local("Start now")
    assert checklist.goal == "Start now"
    assert len(checklist.slots) == 1
    assert checklist.slots[0].key == "goal"
    assert chat.calls == []


def test_ingest_part_sends_images_as_multimodal_messages():
    """Test image batches are passed to the chat model as image messages."""
    chat = FakeChat('{"filled":[],"summary":"Saw images."}')
    checklist = InformationChecklist(slots=[InfoSlot(key="reference", description="Reference")])
    engine = ChecklistEngine(chat_model=chat)

    engine.ingest_part(checklist, text="see these", image_bytes_list=[b"one", b"two"])

    messages = chat.calls[0][0]
    assert [message.image_bytes for message in messages[1:]] == [b"one", b"two"]
    assert messages[0].image_bytes is None


def test_information_checklist_serialization_round_trip():
    """Test checklist and slot serialization preserves state."""
    checklist = InformationChecklist(
        goal="Goal",
        slots=[
            InfoSlot(
                key="dataset",
                description="Which dataset?",
                status=SlotStatus.FILLED,
                value="ImageNet",
            )
        ],
        summaries=["Named dataset."],
    )

    restored = InformationChecklist.from_dict(checklist.to_dict())

    assert restored == checklist


def test_parse_json_allows_markdown_fence_noise():
    """Test model JSON can be wrapped in common markdown output."""
    engine = ChecklistEngine(
        chat_model=FakeChat('Sure.\n```json\n{"slots":[{"key":"goal","description":"Goal?"}]}\n```')
    )

    checklist = engine.build_checklist("Goal")

    assert [slot.key for slot in checklist.slots] == ["goal"]


def test_live_session_checklist_flow_with_fake_engine():
    """Test LiveSession optional checklist path delegates to its engine."""

    class FakeEngine:
        def __init__(self) -> None:
            self.started: list[str] = []
            self.ingested: list[tuple[str, list[bytes] | None]] = []

        def build_checklist(self, goal: str) -> InformationChecklist:
            self.started.append(goal)
            return InformationChecklist(
                goal=goal, slots=[InfoSlot(key="dataset", description="Dataset")]
            )

        def ingest_part(
            self,
            checklist: InformationChecklist,
            *,
            text: str = "",
            image_bytes_list: list[bytes] | None = None,
        ) -> InformationChecklist:
            self.ingested.append((text, image_bytes_list))
            checklist.slots[0].status = SlotStatus.FILLED
            checklist.slots[0].value = "ImageNet"
            checklist.summaries.append("Named dataset.")
            return checklist

        def missing_questions(self, checklist: InformationChecklist) -> list[str]:
            return [slot.description for slot in checklist.missing()]

    fake_engine = FakeEngine()
    live = LiveSession(session=WorkflowSession(), checklist_engine=fake_engine)

    checklist = live.start_task("Compare models")
    updated = live.ingest("Dataset is ImageNet", image_bytes_list=[b"png"])
    questions = live.ask_missing()

    assert checklist.goal == "Compare models"
    assert updated.filled()[0].value == "ImageNet"
    assert questions == []
    assert fake_engine.started == ["Compare models"]
    assert fake_engine.ingested == [("Dataset is ImageNet", [b"png"])]


def test_partial_status_when_hedged():
    """Hedged values set status to PARTIAL and keep slot in missing()."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"model","value":"可能用 GPT"}],"summary":"user unsure about model"}'
        )
    )
    checklist = InformationChecklist(
        goal="g",
        slots=[InfoSlot(key="model", description="Which model?", status=SlotStatus.UNKNOWN)],
    )
    engine.ingest_part(checklist, text="模型可能用 GPT 吧，还没定")
    assert checklist.slots[0].status == SlotStatus.PARTIAL
    assert checklist.slots[0].value == "可能用 GPT"
    assert checklist.slots[0] in checklist.missing()


def test_conflict_detection_when_values_differ():
    """Two conflicting sources set CONFLICTED status."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"deadline","value":"Friday"}],"summary":"deadline Friday"}'
        )
    )
    checklist = InformationChecklist(
        goal="g",
        slots=[
            InfoSlot(
                key="deadline",
                description="When?",
                status=SlotStatus.CONFIRMED,
                value="Monday",
                sources=[],
            )
        ],
    )
    engine.ingest_part(checklist, text="Actually the deadline is Friday")
    assert checklist.slots[0].status == SlotStatus.CONFLICTED
    assert checklist.slots[0].value == "Monday"  # original preserved
    assert len(checklist.slots[0].conflicting_sources) == 1
    assert checklist.slots[0].conflicting_sources[0].text == "intake segment"


def test_multiple_references_accumulate_without_becoming_a_conflict():
    """Changing screen/file references are complementary, not contradictory."""
    engine = ChecklistEngine(
        chat_model=FakeChat(
            '{"filled":[{"key":"reference","value":"second-screen.png"}],'
            '"summary":"用户切换到第二个参考页面"}'
        )
    )
    checklist = InformationChecklist(
        slots=[
            InfoSlot(
                key="reference",
                description="参考材料",
                status=SlotStatus.CONFIRMED,
                value="first-screen.png",
            )
        ]
    )

    engine.ingest_part(checklist, text="现在再看这一页")

    slot = checklist.slots[0]
    assert slot.status == SlotStatus.CONFIRMED
    assert slot.value.splitlines() == ["first-screen.png", "second-screen.png"]
    assert slot.conflicting_sources == []


def test_completion_ratio_calculation():
    """completion_ratio() returns correct fraction."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="a", status=SlotStatus.CONFIRMED, description="A"),
            InfoSlot(key="b", status=SlotStatus.CONFIRMED, description="B"),
            InfoSlot(key="c", status=SlotStatus.UNKNOWN, description="C"),
            InfoSlot(key="d", status=SlotStatus.PARTIAL, description="D"),
        ]
    )
    assert checklist.completion_ratio() == 0.5  # 2/4


def test_partial_and_conflicted_helpers():
    """partial() and conflicted() return correct subsets."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="a", status=SlotStatus.CONFIRMED, description="A"),
            InfoSlot(key="b", status=SlotStatus.PARTIAL, description="B"),
            InfoSlot(key="c", status=SlotStatus.CONFLICTED, description="C"),
            InfoSlot(key="d", status=SlotStatus.UNKNOWN, description="D"),
        ]
    )
    assert [s.key for s in checklist.partial()] == ["b"]
    assert [s.key for s in checklist.conflicted()] == ["c"]


def test_slot_serialization_preserves_sources():
    """Round-trip preserves source lists."""
    from cybercolleague.workflow.information_checklist import SlotSource

    slot = InfoSlot(
        key="goal",
        description="Goal",
        status=SlotStatus.CONFIRMED,
        value="Build dashboard",
        sources=[
            SlotSource(text="user said at 02:14", source_type="user_speech", confidence=1.0),
        ],
    )
    restored = InfoSlot.from_dict(slot.to_dict())
    assert restored.status == SlotStatus.CONFIRMED
    assert restored.value == "Build dashboard"
    assert len(restored.sources) == 1
    assert restored.sources[0].text == "user said at 02:14"


def test_is_empty_and_is_confirmed_properties():
    """is_empty and is_confirmed properties work across statuses."""
    assert InfoSlot(key="a", description="A", status=SlotStatus.UNKNOWN).is_empty
    assert InfoSlot(key="a", description="A", status=SlotStatus.EMPTY).is_empty
    assert not InfoSlot(key="a", description="A", status=SlotStatus.PARTIAL).is_empty
    assert InfoSlot(key="a", description="A", status=SlotStatus.CONFIRMED).is_confirmed
    assert InfoSlot(key="a", description="A", status=SlotStatus.FILLED).is_confirmed
    assert not InfoSlot(key="a", description="A", status=SlotStatus.CONFLICTED).is_confirmed


def test_generalized_course_project_scope_blocks_bare_course_and_allows_scoped_project():
    """Course-project framing stripping works for any course name, not just one hardcode."""
    engine = ChecklistEngine(chat_model=FakeChat(""))

    bare = engine.assess_execution_readiness(
        InformationChecklist(goal="我想完成操作系统课程大作业", slots=[]),
        transcript="我想完成操作系统课程大作业",
    )
    scoped = engine.assess_execution_readiness(
        InformationChecklist(
            goal="我想完成操作系统课程大作业，实现进程调度可视化网页并输出报告",
            slots=[],
        ),
        transcript="我想完成操作系统课程大作业，实现进程调度可视化网页并输出报告",
    )

    assert bare.ready is False
    assert len(bare.blocking_questions) == 1
    assert "课程项目" in bare.blocking_questions[0]
    assert scoped.ready is True
    assert scoped.blocking_questions == []
