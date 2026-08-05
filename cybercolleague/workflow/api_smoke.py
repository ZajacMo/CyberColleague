"""End-to-end smoke flow for workflow API endpoints."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from .service import WorkflowService


def _expect_ok(response, label: str) -> dict[str, Any]:
    if response.status_code != 200:
        raise RuntimeError(
            f"{label} failed with {response.status_code}: {response.text}"
        )
    return response.json()


def run_workflow_api_smoke(base_dir: Path | None = None) -> dict[str, Any]:
    """Run a small workflow lifecycle through the HTTP API."""
    try:
        from fastapi.testclient import TestClient
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Workflow API smoke requires FastAPI test dependencies. "
            "Install the project web dependencies before running this script."
        ) from exc

    from cybercolleague.ui.main import app

    from .api import get_workflow_service

    root = base_dir or Path(tempfile.mkdtemp(prefix="cybercolleague-workflow-api-"))
    previous_override = app.dependency_overrides.get(get_workflow_service)
    app.dependency_overrides[get_workflow_service] = (
        lambda: WorkflowService(base_dir=root)
    )

    try:
        with TestClient(app) as client:
            started = _expect_ok(
                client.post(
                    "/api/workflows",
                    json={"goal": "Continue the research project"},
                ),
                "start workflow",
            )
            session_id = started["session_id"]

            with_context = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/context",
                    json={
                        "text": "The project brief and result image are the source of truth.",
                        "title": "Project materials",
                    },
                ),
                "add context",
            )
            with_resource = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/open",
                    json={
                        "title": "result.png",
                        "path": "/work/result.png",
                        "text": "User opened the latest result image.",
                        "pinned": True,
                    },
                ),
                "open resource",
            )
            resource_item_id = with_resource["snapshot"]["context"]["items"][-1]["id"]
            updated_resource = _expect_ok(
                client.patch(
                    f"/api/workflows/{session_id}/context/{resource_item_id}",
                    json={
                        "role": "current_state",
                        "importance": "high",
                        "pinned": True,
                        "note": "The image shows the current research result to inspect.",
                    },
                ),
                "update resource context",
            )
            tool_request = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/tool-request",
                    json={
                        "tool_name": "screen_observe",
                        "summary": "Observe current workspace",
                        "reason": "Collect current local context before acting.",
                        "input_preview": "desktop snapshot",
                        "correlation_id": "smoke-tool-1",
                    },
                ),
                "record tool request",
            )
            tool_result = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/tool-result",
                    json={
                        "tool_name": "screen_observe",
                        "summary": "Workspace observation recorded",
                        "success": True,
                        "output_preview": "project brief and result image visible",
                        "correlation_id": "smoke-tool-1",
                    },
                ),
                "record tool result",
            )
            answered_scope = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/answer",
                    json={
                        "question_id": "missing_project_scope",
                        "answer": "workflow module",
                    },
                ),
                "answer project scope",
            )
            answered_output = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/answer",
                    json={
                        "question_id": "missing_expected_output",
                        "answer": "analysis and code changes",
                    },
                ),
                "answer expected output",
            )
            ready = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/answer",
                    json={
                        "question_id": "missing_execution_boundary",
                        "answer": "ask before edits",
                    },
                ),
                "answer execution boundary",
            )
            checkpoint = _expect_ok(
                client.post(
                    f"/api/workflows/{session_id}/checkpoint",
                    json={"text": "Workflow API smoke reached ready_to_act."},
                ),
                "record checkpoint",
            )
            status = _expect_ok(
                client.get(f"/api/workflows/{session_id}/status"),
                "get status",
            )
            activity = _expect_ok(
                client.get(f"/api/workflows/{session_id}/activity?limit=3"),
                "get activity",
            )
            next_action = _expect_ok(
                client.get(f"/api/workflows/{session_id}/next"),
                "get next action",
            )
            handoff = _expect_ok(
                client.get(f"/api/workflows/{session_id}/handoff"),
                "get handoff",
            )
            listed = _expect_ok(client.get("/api/workflows"), "list workflows")
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_workflow_service, None)
        else:
            app.dependency_overrides[get_workflow_service] = previous_override

    guidance = next_action["workflow_guidance"]
    summary = next_action["next_action_summary"]
    health = next_action["workflow_health"]
    action_plan = guidance.get("action_plan") or []
    suggested_target = guidance.get("suggested_target") or {}

    return {
        "base_dir": str(root),
        "session_id": session_id,
        "turns": [
            started["turn"]["kind"],
            with_context["turn"]["kind"],
            with_resource["turn"]["kind"],
            updated_resource["turn"]["kind"],
            tool_request["turn"]["kind"],
            tool_result["turn"]["kind"],
            answered_scope["turn"]["kind"],
            answered_output["turn"]["kind"],
            ready["turn"]["kind"],
            checkpoint["turn"]["kind"],
        ],
        "final_turn": checkpoint["turn"]["kind"],
        "next_step": checkpoint["turn"]["next_step_title"],
        "workflow_count": len(listed["workflows"]),
        "workflow_list_health_state": listed["workflows"][0]["health_state"],
        "workflow_list_next_intent": listed["workflows"][0]["next_intent"],
        "activity_event_count": activity["event_count"],
        "recent_activity_count": len(activity["events"]),
        "can_act": next_action["can_act"],
        "next_action": next_action["next_step_title"],
        "guidance_intent": guidance["primary_intent"],
        "guidance_priority": guidance["priority"],
        "guidance_execution_risk": guidance["execution_risk"],
        "guidance_display_message": guidance["display_message"],
        "guidance_action": guidance["suggested_action"],
        "guidance_first_step": action_plan[0] if action_plan else {},
        "guidance_requires_confirmation": guidance["requires_confirmation"],
        "guidance_target": (
            suggested_target.get("title")
            or suggested_target.get("uri_or_path")
            or suggested_target.get("id", "")
        ),
        "summary_intent": summary["intent"],
        "summary_first_step": summary["first_step_kind"],
        "summary_conversation_mode": summary["conversation_mode"],
        "workflow_health_state": health["state"],
        "workflow_health_score": health["score"],
        "readiness_score": next_action["action_readiness"]["readiness_score"],
        "operator_brief": handoff["operator_brief"],
        "operator_brief_has_health": "Health:" in handoff["operator_brief"],
        "handoff_activity_count": handoff["activity_summary"]["event_count"],
        "handoff_latest_context_update": handoff["activity_summary"][
            "latest_context_update"
        ],
        "handoff_readiness_score": handoff["action_readiness"]["readiness_score"],
        "handoff_can_act": handoff["can_act"],
        "handoff_next_step": handoff["next_step_title"],
        "handoff_guidance_intent": handoff["workflow_guidance"]["primary_intent"],
        "status": status,
    }
