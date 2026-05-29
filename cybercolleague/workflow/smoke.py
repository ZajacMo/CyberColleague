"""End-to-end smoke flow for the workflow service."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from cybercolleague.context import ContextSource

from .service import WorkflowService


def run_workflow_smoke(base_dir: Path | None = None) -> dict[str, Any]:
    """Run a small workflow lifecycle and return key checkpoints."""
    root = base_dir or Path(tempfile.mkdtemp(prefix="cybercolleague-workflow-"))
    service = WorkflowService(base_dir=root)

    started = service.start_workflow("Continue the research project")
    session_id = started.session.work.id

    with_context = service.add_context(
        session_id,
        "The Obsidian project plan is the source of truth.",
        title="Project Plan",
    )
    with_resource = service.open_resource(
        session_id,
        source=ContextSource.OBSIDIAN,
        title="Project Plan",
        uri_or_path="obsidian://project-plan",
        description="User opened the project outline.",
        pinned=True,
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
    status = service.get_status(session_id)

    return {
        "base_dir": str(root),
        "session_id": session_id,
        "turns": [
            started.turn.kind.value,
            with_context.turn.kind.value,
            with_resource.turn.kind.value,
            answered_scope.turn.kind.value,
            answered_output.turn.kind.value,
            ready.turn.kind.value,
            checkpoint.turn.kind.value,
        ],
        "final_turn": checkpoint.turn.kind.value,
        "next_step": checkpoint.turn.next_step_title,
        "workflow_count": len(service.list_workflows()),
        "status": status,
    }
