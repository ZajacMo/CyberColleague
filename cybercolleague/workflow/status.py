"""Status view helpers for workflow sessions."""

from __future__ import annotations

from typing import Any

from .clarification_policy import (
    get_active_session_questions,
    get_pending_session_questions,
    get_required_session_questions,
)
from .session import WorkflowSession


def build_workflow_status(session: WorkflowSession) -> dict[str, Any]:
    """Build a compact status view without mutating the workflow."""
    active_questions = get_active_session_questions(session, record_events=False)
    required_questions = get_required_session_questions(session)
    pending_questions = get_pending_session_questions(session)
    pinned_items = session.context.get_pinned_items()

    return {
        "session_id": session.work.id,
        "goal": session.work.goal,
        "status": session.work.status.name,
        "known_facts": session.work.known_facts,
        "active_questions": [_question_to_dict(question) for question in active_questions],
        "required_questions": [_question_to_dict(question) for question in required_questions],
        "pending_questions": [_question_to_dict(question) for question in pending_questions],
        "context_count": len(session.context.items),
        "pinned_context_count": len(pinned_items),
        "event_count": len(session.events.events),
        "latest_events": [
            event.to_dict()
            for event in session.events.get_recent(5)
        ],
    }


def _question_to_dict(question) -> dict[str, Any]:
    return {
        "id": question.id,
        "question": question.question,
        "reason": question.reason,
        "required": question.required,
        "answer_type": question.answer_type.value,
    }
