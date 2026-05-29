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
        "context_inventory": build_context_inventory(session.context.items),
        "context_count": len(session.context.items),
        "pinned_context_count": len(pinned_items),
        "event_count": len(session.events.events),
        "latest_events": [
            event.to_dict()
            for event in session.events.get_recent(5)
        ],
    }


def build_action_readiness(
    *,
    turn_kind: str,
    clarification_summary: dict[str, Any],
    context_inventory: dict[str, Any],
) -> dict[str, Any]:
    """Build a compact readiness view for deciding whether an agent can act."""
    blockers = []
    warnings = []

    if clarification_summary.get("has_blockers"):
        blockers.append("clarification_required")
    if context_inventory.get("total", 0) == 0:
        blockers.append("no_context")
    if context_inventory.get("unresolved_reference_ids"):
        warnings.append("unresolved_reference_roles")

    can_act = turn_kind == "ready_to_act" and not blockers
    if blockers:
        recommended_focus = "ask_user"
    elif warnings:
        recommended_focus = "clarify_or_observe"
    else:
        recommended_focus = "execute_next_step"

    return {
        "can_act": can_act,
        "blockers": blockers,
        "warnings": warnings,
        "recommended_focus": recommended_focus,
    }


def build_context_inventory(items: list[Any], *, limit: int = 8) -> dict[str, Any]:
    """Summarize context resources by source, role, and action relevance."""
    source_counts: dict[str, int] = {}
    role_counts: dict[str, int] = {}
    resources = []
    unresolved_reference_ids = []
    pinned_ids = []
    high_priority_ids = []

    for item in items:
        source = _item_value(item, "source")
        role = _item_value(item, "role")
        item_id = _item_value(item, "id")
        pinned = bool(_item_value(item, "pinned"))
        importance = _item_value(item, "importance")

        source_counts[source] = source_counts.get(source, 0) + 1
        role_counts[role] = role_counts.get(role, 0) + 1

        if role == "reference":
            unresolved_reference_ids.append(item_id)
        if pinned:
            pinned_ids.append(item_id)
        if pinned or importance in {"high", "critical"}:
            high_priority_ids.append(item_id)

        if source not in {"user_speech", "user_text", "unknown"}:
            resources.append(
                {
                    "id": item_id,
                    "title": _item_value(item, "title"),
                    "source": source,
                    "role": role,
                    "uri_or_path": _item_value(item, "uri_or_path"),
                    "importance": importance,
                    "pinned": pinned,
                }
            )

    return {
        "total": len(items),
        "resource_count": len(resources),
        "pinned_count": len(pinned_ids),
        "source_counts": source_counts,
        "role_counts": role_counts,
        "resources": resources[-limit:] if limit > 0 else resources,
        "unresolved_reference_ids": [
            item_id for item_id in unresolved_reference_ids if item_id
        ],
        "pinned_ids": [
            item_id for item_id in pinned_ids if item_id
        ],
        "high_priority_ids": [
            item_id for item_id in high_priority_ids if item_id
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


def _item_value(item: Any, field_name: str) -> Any:
    if isinstance(item, dict):
        return item.get(field_name, "")
    value = getattr(item, field_name, "")
    if hasattr(value, "value"):
        return value.value
    return value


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
