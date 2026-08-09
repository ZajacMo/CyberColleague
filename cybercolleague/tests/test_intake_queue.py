"""Tests for asynchronous checklist intake."""

from __future__ import annotations

import time

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.workflow import LiveSession, WorkflowSession
from cybercolleague.workflow.information_checklist import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    IntakeDelta,
    SlotStatus,
)
from cybercolleague.workflow.intake_queue import IntakeQueue


class FakeChat(ChatModel):
    """Return one fixed response while recording calls."""

    def __init__(self, response: str, *, fail: bool = False) -> None:
        self.response = response
        self.fail = fail
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        """Record the call and return the configured response."""
        self.calls.append((list(messages), system))
        if self.fail:
            raise RuntimeError("model failed")
        return self.response


class FakeQueueEngine:
    """Deterministic fake engine for queue tests."""

    def __init__(self, *, delay: float = 0.0, fail_text: str = "") -> None:
        self.delay = delay
        self.fail_text = fail_text
        self.applies: list[str] = []
        self.apply_depth = 0
        self.max_apply_depth = 0

    def compute_delta(
        self,
        checklist_snapshot: dict,
        *,
        text: str = "",
        image_bytes_list: list[bytes] | None = None,
    ) -> IntakeDelta:
        if self.delay:
            time.sleep(self.delay)
        if text == self.fail_text:
            raise RuntimeError("bad segment")
        key, _, value = text.partition("=")
        return IntakeDelta(filled=[{"key": key, "value": value or text}], summary=f"summary:{text}")

    def apply_delta(self, checklist: InformationChecklist, delta: IntakeDelta) -> None:
        self.apply_depth += 1
        self.max_apply_depth = max(self.max_apply_depth, self.apply_depth)
        try:
            time.sleep(0.001)
            by_key = {slot.key: slot for slot in checklist.slots}
            for item in delta.filled:
                slot = by_key.get(str(item["key"]))
                if slot is not None:
                    slot.status = SlotStatus.FILLED
                    slot.value = str(item["value"])
                    self.applies.append(slot.key)
            if delta.summary:
                checklist.summaries.append(delta.summary)
        finally:
            self.apply_depth -= 1


def test_submit_pending_and_drain_updates_checklist():
    """Test submitted segments are pending until drained and then applied."""
    checklist = InformationChecklist(slots=[InfoSlot(key="dataset", description="Dataset")])
    engine = FakeQueueEngine(delay=0.01)
    queue = IntakeQueue(engine=engine, checklist=checklist, max_workers=2)

    queue.submit(text="dataset=ImageNet")

    assert queue.pending() == 1
    progress: list[tuple[int, int]] = []
    assert queue.drain(on_progress=lambda done, total: progress.append((done, total)))
    assert queue.pending() == 0
    assert checklist.slots[0].status == SlotStatus.FILLED
    assert checklist.slots[0].value == "ImageNet"
    assert progress[-1] == (1, 1)
    assert queue.status() == {
        "submitted": 1,
        "completed": 1,
        "understood": 1,
        "degraded": 0,
        "failed": 0,
        "pending": 0,
    }
    assert queue.reset_status() is True
    assert queue.status() == {
        "submitted": 0,
        "completed": 0,
        "understood": 0,
        "degraded": 0,
        "failed": 0,
        "pending": 0,
    }
    queue.shutdown()


def test_parallel_compute_serial_apply_fills_all_slots():
    """Test many concurrent segments are all applied with one apply at a time."""
    slots = [InfoSlot(key=f"slot_{index}", description=f"Slot {index}") for index in range(10)]
    checklist = InformationChecklist(slots=slots)
    engine = FakeQueueEngine(delay=0.01)
    queue = IntakeQueue(engine=engine, checklist=checklist, max_workers=4)

    for index in range(10):
        queue.submit(text=f"slot_{index}=value_{index}")

    assert queue.drain()
    assert queue.pending() == 0
    assert {slot.key: slot.value for slot in checklist.slots} == {
        f"slot_{index}": f"value_{index}" for index in range(10)
    }
    assert engine.max_apply_depth == 1
    queue.shutdown()


def test_apply_delta_keeps_strict_hedge_check():
    """Test hedged deltas still go through the strict filled-value filter."""
    checklist = InformationChecklist(slots=[InfoSlot(key="dataset", description="Dataset")])
    engine = ChecklistEngine(chat_model=FakeChat(""))

    engine.apply_delta(
        checklist,
        IntakeDelta(
            filled=[{"key": "dataset", "value": "还没定，可能用 LongBench"}], summary="unclear"
        ),
    )

    assert checklist.slots[0].status == SlotStatus.PARTIAL
    assert checklist.summaries == ["unclear"]


def test_compute_delta_does_not_mutate_snapshot_or_checklist():
    """Test delta computation is side-effect free for caller-owned state."""
    chat = FakeChat('{"filled":[{"key":"dataset","value":"ImageNet"}],"summary":"named dataset"}')
    engine = ChecklistEngine(chat_model=chat)
    checklist = InformationChecklist(slots=[InfoSlot(key="dataset", description="Dataset")])
    snapshot = checklist.to_dict()

    delta = engine.compute_delta(snapshot, text="Dataset is ImageNet")

    assert delta == IntakeDelta(
        filled=[{"key": "dataset", "value": "ImageNet"}],
        summary="named dataset",
    )
    assert snapshot == checklist.to_dict()
    assert checklist.slots[0].status == SlotStatus.UNKNOWN


def test_single_segment_failure_does_not_break_queue():
    """Test one failed compute only drops that segment and drain still succeeds."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="ok", description="OK"),
            InfoSlot(key="later", description="Later"),
        ]
    )
    engine = FakeQueueEngine(delay=0.001, fail_text="bad")
    queue = IntakeQueue(engine=engine, checklist=checklist, max_workers=3)

    queue.submit(text="ok=first")
    queue.submit(text="bad")
    queue.submit(text="later=second")

    assert queue.drain()
    assert queue.pending() == 0
    assert checklist.slots[0].value == "first"
    assert checklist.slots[1].value == "second"
    assert queue.status() == {
        "submitted": 3,
        "completed": 2,
        "understood": 2,
        "degraded": 0,
        "failed": 1,
        "pending": 0,
    }
    queue.shutdown()


def test_default_queue_processes_speech_in_order_with_fresh_snapshots():
    """Segment N sees checklist changes discovered by segment N-1."""

    class SnapshotEngine(FakeQueueEngine):
        def __init__(self) -> None:
            super().__init__()
            self.snapshots: list[dict] = []

        def compute_delta(
            self,
            checklist_snapshot: dict,
            *,
            text: str = "",
            image_bytes_list: list[bytes] | None = None,
        ) -> IntakeDelta:
            self.snapshots.append(checklist_snapshot)
            if text == "discover language":
                return IntakeDelta(
                    filled=[],
                    discovered=[{"key": "language", "description": "使用什么语言？"}],
                    summary=text,
                )
            return IntakeDelta(filled=[{"key": "language", "value": "Python"}], summary=text)

        def apply_delta(self, checklist: InformationChecklist, delta: IntakeDelta) -> None:
            ChecklistEngine(chat_model=FakeChat("")).apply_delta(checklist, delta)

    checklist = InformationChecklist()
    engine = SnapshotEngine()
    queue = IntakeQueue(engine=engine, checklist=checklist)

    queue.submit(text="discover language")
    queue.submit(text="Python")

    assert queue.drain()
    assert engine.snapshots[0]["slots"] == []
    assert engine.snapshots[1]["slots"][0]["key"] == "language"
    assert checklist.slots[0].value == "Python"
    assert checklist.slots[0].status == SlotStatus.CONFIRMED
    queue.shutdown()


def test_compute_delta_falls_back_on_llm_error():
    """Test model errors produce a fallback summary delta instead of raising."""
    engine = ChecklistEngine(chat_model=FakeChat("", fail=True))

    delta = engine.compute_delta({"slots": []}, text="raw explanation")

    assert delta == IntakeDelta(filled=[], summary="raw explanation", understood=False)


def test_live_session_async_intake_flow_with_fake_engine():
    """Test LiveSession start_task, ingest_async, drain_intake, and ask_missing."""

    class FakeLiveEngine(FakeQueueEngine):
        def build_checklist(self, goal: str) -> InformationChecklist:
            return InformationChecklist(
                goal=goal,
                slots=[InfoSlot(key="dataset", description="Dataset")],
            )

        def missing_questions(self, checklist: InformationChecklist) -> list[str]:
            return [slot.description for slot in checklist.missing()]

    live = LiveSession(session=WorkflowSession(), checklist_engine=FakeLiveEngine(delay=0.01))

    checklist = live.start_task("Compare models")
    live.ingest_async("dataset=ImageNet")

    assert live.pending_intake() == 1
    assert live.drain_intake()
    assert checklist.filled()[0].value == "ImageNet"
    assert live.ask_missing() == []
    live.stop()
