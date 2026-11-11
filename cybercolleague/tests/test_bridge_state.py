"""Tests for durable desktop bridge sessions."""

import json
import os

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.bridge import BridgeSession
from cybercolleague.bridge_state import BridgeStateStore
from cybercolleague.workflow import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    LiveSession,
    SlotStatus,
    WorkflowSession,
)


class OfflineChat(ChatModel):
    """Avoid model and network dependencies in bridge-state tests."""

    def reply(self, messages, *, system="") -> str:
        return ""


def test_bridge_state_round_trips_workflow_checklist_and_history(tmp_path):
    """Bridge state restores the task brain plus live intake state."""
    original = _offline_bridge().live
    original.session.add_user_goal("Continue the experiment")
    original.session.add_user_context("Accuracy is the primary metric.")
    original.checklist = InformationChecklist(
        goal="Continue the experiment",
        slots=[
            InfoSlot(
                key="metric",
                description="Success metric",
                status=SlotStatus.FILLED,
                value="accuracy",
            )
        ],
    )
    original.history = [
        ChatMessage(role="user", content="Use the latest dataset."),
        ChatMessage(role="assistant", content="I will verify the baseline first."),
    ]
    original._active_intake_segments = ["First segment", "第二段"]
    original._intake_segment_count = 2
    original._intake_trace_id = "20260816T080000Z-testtrace"
    original._intake_trace_started_at = "2026-08-16T08:00:00+00:00"
    store = BridgeStateStore(tmp_path)

    path = store.save("agent:session-1", original)
    restored = _offline_bridge().live

    assert store.restore("agent:session-1", restored) is True
    assert restored.session.work.goal == "Continue the experiment"
    assert restored.session.context.items[-1].content == "Accuracy is the primary metric."
    assert restored.checklist.slots[0].value == "accuracy"
    assert restored.history[-1].content == "I will verify the baseline first."
    assert restored._active_intake_segments == ["First segment", "第二段"]
    assert restored._intake_segment_count == 2
    assert restored._intake_trace_id == "20260816T080000Z-testtrace"
    assert restored._intake_trace_started_at == "2026-08-16T08:00:00+00:00"
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600


def test_bridge_state_appends_immutable_intake_trace_events(tmp_path):
    """Each test round retains its own chronological decision history."""
    store = BridgeStateStore(tmp_path)

    path = store.append_intake_trace(
        "20260816T080000Z-testtrace",
        {"event": "speech_ingested", "spoken_segments": ["输出一个 Word 文档"]},
    )
    store.append_intake_trace(
        "20260816T080000Z-testtrace",
        {"event": "first_round_decision", "decision": "ask_first_round_question"},
    )

    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [event["event"] for event in events] == [
        "speech_ingested",
        "first_round_decision",
    ]
    assert events[0]["spoken_segments"] == ["输出一个 Word 文档"]
    assert events[1]["decision"] == "ask_first_round_question"
    assert all(event["recorded_at"] for event in events)
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600


def test_bridge_state_ignores_corrupted_or_different_session(tmp_path):
    """Corrupt state and another session key cannot poison the active session."""
    store = BridgeStateStore(tmp_path)
    original = _offline_bridge().live
    original.session.add_user_goal("Private goal")
    path = store.save("agent:session-1", original)
    path.write_text("not json", encoding="utf-8")

    restored = _offline_bridge().live

    assert store.restore("agent:session-1", restored) is False
    assert store.restore("agent:session-2", restored) is False
    assert restored.session.work.goal == ""


def test_bridge_state_migrates_version_one_without_its_legacy_checklist(tmp_path):
    """The upgrade preserves task memory but drops the polluted old checklist."""
    store = BridgeStateStore(tmp_path)
    original = _offline_bridge().live
    original.session.add_user_goal("帮我完成论文的预实验")
    original.checklist = InformationChecklist(
        goal="帮我完成论文的预实验",
        slots=[InfoSlot(key="goal", description="What outcome?", value="old")],
    )
    path = store.save("desktop:primary", original)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["version"] = 1
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    restored = _offline_bridge().live

    assert store.restore("desktop:primary", restored) is True
    assert restored.session.work.goal == "帮我完成论文的预实验"
    assert restored.checklist is None


def test_bridge_state_removes_legacy_fake_listening_turns(tmp_path):
    """Old failed conversations do not reappear as fake colleague replies."""
    original = _offline_bridge().live
    original.history = [
        ChatMessage(role="user", content="Can you see the other window?"),
        ChatMessage(role="assistant", content="我在听，你继续。"),
        ChatMessage(role="user", content="Keep this real answer."),
        ChatMessage(role="assistant", content="I understand the requirement."),
    ]
    store = BridgeStateStore(tmp_path)
    store.save("agent:session-1", original)
    restored = _offline_bridge().live

    assert store.restore("agent:session-1", restored) is True
    assert restored.history == [
        ChatMessage(role="user", content="Keep this real answer."),
        ChatMessage(role="assistant", content="I understand the requirement."),
    ]


def test_bridge_state_removes_legacy_raw_intake_replies(tmp_path):
    """Old transcript echoes and English checklist templates disappear after upgrade."""
    original = _offline_bridge().live
    original.history = [
        ChatMessage(role="assistant", content="我这次只听清了“赛博同事”，内容太短。"),
        ChatMessage(
            role="assistant",
            content=("我理解到：请不吝点赞，转发。\n1. What outcome should this task achieve?"),
        ),
        ChatMessage(
            role="assistant",
            content=(
                "我已经记下刚才的信息。还需要确认："
                "What is the current state or starting point? "
                "What constraints, requirements, or limits apply?"
            ),
        ),
        ChatMessage(role="assistant", content="我已经记下刚才的信息。"),
    ]
    store = BridgeStateStore(tmp_path)
    store.save("agent:session-1", original)
    restored = _offline_bridge().live

    assert store.restore("agent:session-1", restored) is True
    assert restored.history == [ChatMessage(role="assistant", content="我已经记下刚才的信息。")]


def _offline_bridge() -> BridgeSession:
    chat = OfflineChat()
    return BridgeSession(
        live=LiveSession(
            session=WorkflowSession(),
            chat_model=chat,
            checklist_engine=ChecklistEngine(chat_model=chat),
            scheduler=None,
            attach_screen=False,
        )
    )
