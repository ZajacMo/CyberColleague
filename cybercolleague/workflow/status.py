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
        "clarification_summary": build_clarification_summary(
            active_questions,
            required_questions=required_questions,
            pending_questions=pending_questions,
        ),
        "context_count": len(session.context.items),
        "pinned_context_count": len(pinned_items),
        "event_count": len(session.events.events),
        "latest_events": [
            event.to_dict()
            for event in session.events.get_recent(5)
        ],
    }


def build_clarification_summary(
    active_questions: list[Any],
    *,
    required_questions: list[Any] | None = None,
    pending_questions: list[Any] | None = None,
) -> dict[str, Any]:
    """Summarize the clarification queue for UI and agent callers."""
    required_questions = required_questions or []
    pending_questions = pending_questions or []
    next_question = _first_question(required_questions, pending_questions, active_questions)

    return {
        "has_blockers": bool(required_questions),
        "active_count": len(active_questions),
        "required_count": len(required_questions),
        "pending_count": len(pending_questions),
        "blocking_question_ids": [
            _question_id(question)
            for question in required_questions
        ],
        "pending_question_ids": [
            _question_id(question)
            for question in pending_questions
        ],
        "next_question": _question_to_dict(next_question) if next_question else None,
    }


def _first_question(*question_groups: list[Any]) -> Any | None:
    for questions in question_groups:
        if questions:
            return questions[0]
    return None


def _question_id(question: Any) -> str:
    if isinstance(question, dict):
        return str(question.get("id", ""))
    return str(question.id)


def _question_to_dict(question) -> dict[str, Any]:
    if isinstance(question, dict):
        return question

    return {
        "id": question.id,
        "question": question.question,
        "reason": question.reason,
        "required": question.required,
        "answer_type": question.answer_type.value,
    }
