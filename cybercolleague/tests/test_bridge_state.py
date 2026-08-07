"""Tests for durable desktop bridge sessions."""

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
