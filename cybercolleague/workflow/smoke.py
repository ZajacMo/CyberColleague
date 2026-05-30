"""End-to-end smoke flow for the workflow service."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from cybercolleague.context import ContextImportance, ContextRole

from .service import WorkflowService


def run_workflow_smoke(base_dir: Path | None = None) -> dict[str, Any]:
    """Run a small workflow lifecycle and return key checkpoints."""
    root = base_dir or Path(tempfile.mkdtemp(prefix="cybercolleague-workflow-"))
    service = WorkflowService(base_dir=root)

    started = service.start_workflow("Continue the research project")
    session_id = started.session.work.id

    with_context = service.add_context(
        session_id,
        "The project brief and current result chart are the source of truth.",
        title="Project materials",
    )
    with_resource = service.open_resource(
        session_id,
        title="research-brief.docx",
        uri_or_path="/work/research-brief.docx",
        description="User opened the current project brief.",
        pinned=True,
    )
    resource_item_id = with_resource.session.context.items[-1].id
    updated_resource = service.update_context_item(
        session_id,
        resource_item_id,
        role=ContextRole.CURRENT_STATE,
        importance=ContextImportance.HIGH,
        pinned=True,
        note="The brief describes the current research state and expected implementation direction.",
    )
    answered_scope = service.answer_question(
        session_id,
        "missing_project_scope",
        "workflow module",
    )
    answered_output = service.answer_question(
        session_id,
        "missing_expected_output",
        "analysis and code changes",
    )
    ready = service.answer_question(
        session_id,
        "missing_execution_boundary",
        "ask before edits",
    )
    checkpoint = service.record_checkpoint(
        session_id,
        "Workflow smoke reached ready_to_act.",
    )
    workflows = service.list_workflows()
    status = service.get_status(session_id)
    next_action = service.get_next_action(session_id)
    handoff = service.get_handoff(session_id)
    guidance = next_action["workflow_guidance"]
    summary = next_action["next_action_summary"]
    health = next_action["workflow_health"]
    action_plan = guidance.get("action_plan") or []
    suggested_target = guidance.get("suggested_target") or {}

    return {
        "base_dir": str(root),
        "session_id": session_id,
        "turns": [
            started.turn.kind.value,
            with_context.turn.kind.value,
            with_resource.turn.kind.value,
            updated_resource.turn.kind.value,
            answered_scope.turn.kind.value,
            answered_output.turn.kind.value,
            ready.turn.kind.value,
            checkpoint.turn.kind.value,
        ],
        "final_turn": checkpoint.turn.kind.value,
        "next_step": checkpoint.turn.next_step_title,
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
        "operator_brief": handoff["operator_brief"],
        "operator_brief_has_health": "Health:" in handoff["operator_brief"],
        "handoff_activity_count": handoff["activity_summary"]["event_count"],
        "handoff_latest_context_update": handoff["activity_summary"][
            "latest_context_update"
        ],
        "readiness_score": next_action["action_readiness"]["readiness_score"],
        "workflow_count": len(workflows),
        "workflow_list_health_state": workflows[0]["health_state"],
        "workflow_list_next_intent": workflows[0]["next_intent"],
        "status": status,
    }
