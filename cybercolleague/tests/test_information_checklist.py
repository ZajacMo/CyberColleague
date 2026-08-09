"""Tests for rolling information checklist intake."""

from __future__ import annotations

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
