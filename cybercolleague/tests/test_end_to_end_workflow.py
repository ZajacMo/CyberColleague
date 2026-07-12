"""Acceptance test for one complete CyberColleague collaboration."""

from __future__ import annotations

from zipfile import ZIP_DEFLATED, ZipFile

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.bridge import BridgeSession, handle_request
from cybercolleague.workflow import ChecklistEngine, LiveSession, WorkflowSession


class OfflineChat(ChatModel):
    """Force deterministic fallback behavior without network access."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return ""

    def reply_stream(self, messages: list[ChatMessage], *, system: str = ""):
        return iter(())


def test_material_to_verified_delivery_end_to_end(tmp_path):
    """A shown Word file can drive clarification, execution, and delivery."""
    document = tmp_path / "research-plan.docx"
    with ZipFile(document, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml",
            """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body><w:p><w:r><w:t>
                Primary objective: reproduce the baseline and compare accuracy before Friday.
              </w:t></w:r></w:p></w:body>
            </w:document>""",
        )

    bridge = _offline_bridge()
    started = _call(bridge, 1, "brain_start", {"goal": "Continue the research experiment"})
    observed = _call(
        bridge,
        2,
        "observe_context",
        {
            "title": "Research plan",
            "uri_or_path": str(document),
            "source": "document",
            "role": "goal",
            "importance": "high",
            "pinned": True,
        },
    )
    studied = _call(bridge, 3, "study_materials")
    questions = _call(bridge, 4, "ask_missing")
    planned = _call(
        bridge,
        5,
        "plan_update",
        {"steps": ["Run the baseline experiment", "Verify and deliver the result"]},
    )

    _call(
        bridge,
        6,
        "execution_update",
        {
            "kind": "tool_started",
            "summary": "Run the baseline experiment",
            "tool_name": "experiment_runner",
            "correlation_id": "experiment-1",
        },
    )
    _call(
        bridge,
        7,
        "execution_update",
        {
            "kind": "tool_succeeded",
            "summary": "Baseline experiment completed",
            "tool_name": "experiment_runner",
            "details": "accuracy=0.91",
            "correlation_id": "experiment-1",
        },
    )
    verified = _call(
        bridge,
        8,
        "execution_update",
        {
            "kind": "verification_passed",
            "summary": "Result file and accuracy were checked",
            "evidence": "results.json contains accuracy=0.91",
            "completed_step": "Verify and deliver the result",
        },
    )
    delivered = _call(
        bridge,
        9,
        "execution_update",
        {
            "kind": "delivered",
            "summary": "Delivered the verified baseline result",
            "details": "results.json",
        },
    )
    handoff = _call(bridge, 10, "brain_handoff")

    assert started["goal"] == "Continue the research experiment"
    assert observed["item"]["uri_or_path"] == str(document)
    assert studied["results"][0]["read_ok"] is True
    assert "reproduce the baseline" in studied["results"][0]["summary"]
    assert questions["questions"]
    assert planned["pending_steps"] == [
        "Run the baseline experiment",
        "Verify and deliver the result",
    ]
    assert verified["task_status"] == "READY_TO_ACT"
    assert delivered["task_status"] == "DELIVERED"
    assert handoff["task_status"] == "DELIVERED"
    assert handoff["completed_steps"] == [
        "Run the baseline experiment",
        "Verify and deliver the result",
    ]
    assert handoff["pending_steps"] == []
    execution_memory = handoff["memory_by_layer"]["execution"]
    assert any(
        item["content"] == "Delivered the verified baseline result" for item in execution_memory
    )


def _call(
    bridge: BridgeSession,
    request_id: int,
    method: str,
    params: dict | None = None,
) -> dict:
    response = handle_request(
        bridge,
        {"id": request_id, "method": method, "params": params or {}},
    )
    assert response["ok"] is True, response
    return response["result"]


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
