"""Single decision point for an active CyberColleague collaboration turn."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from cybercolleague.context import ContextEventType, IntakeDepth

from .clarification_policy import (
    get_pending_session_questions,
    get_required_session_questions,
    record_session_question_asked,
)
from .execution_boundary import DEFAULT_DIMENSION, requires_confirmation
from .status import build_workflow_status


def coordinate_collaboration(
    session: Any,
    *,
    checklist_questions: list[str] | None = None,
    deep_questions: list[str] | None = None,
    user_message: str = "",
    action_dimension: str = DEFAULT_DIMENSION,
) -> dict[str, Any]:
    """Return one authoritative next move and update question/answer state."""
    answered_question_id = _apply_user_message(session, user_message)
    status = build_workflow_status(session)
    directive = _choose_directive(
        session,
        status=status,
        checklist_questions=checklist_questions or [],
        deep_questions=deep_questions or [],
        user_message=user_message,
        action_dimension=action_dimension,
    )
    directive.update(
        {
            "session_id": session.work.id,
            "goal": session.work.goal,
            "task_status": session.work.status.name,
            "answered_question_id": answered_question_id,
            "pending_steps": list(session.work.pending_steps),
            "completed_steps": list(session.work.completed_steps),
            "interrupts_remaining": session.work.interrupts_remaining(),
            "workflow_health": status["workflow_health"],
            "loop_progress": status["loop_progress"],
        }
    )
    return directive


def _apply_user_message(session: Any, user_message: str) -> str:
    message = user_message.strip()
    if not message:
        return ""
    if _message_requests_screen_observation(message):
        session.events.record_user_said(message[:10000])
        return ""
    pending = _pending_question(session)
    if pending:
        session.answer_question(pending["id"], message)
        return pending["id"]
    recent_user_messages = session.events.get_by_type(ContextEventType.USER_SAID)
    if not recent_user_messages or recent_user_messages[-1].summary != message:
        session.events.record_user_said(message[:10000])
    return ""


def _choose_directive(
    session: Any,
    *,
    status: dict[str, Any],
    checklist_questions: list[str],
    deep_questions: list[str],
    user_message: str,
    action_dimension: str,
) -> dict[str, Any]:
    work = session.work
    task_status = work.status.name
    confirmation_required = requires_confirmation(
        work.known_facts.get("execution_boundary"),
        dimension=action_dimension,
    )

    if not work.goal.strip():
        return _question_directive(session, get_required_session_questions(session)[0])

    if _message_requests_screen_observation(user_message):
        return _directive(
            "observe_context",
            "The user explicitly referenced the current desktop or window.",
            next_tool="capture_screen",
        )

    pending_question = _pending_question(session)
    if pending_question:
        return _directive(
            "wait_for_user",
            pending_question["reason"],
            should_ask_user=True,
            question=pending_question["question"],
            question_id=pending_question["id"],
        )

    required_questions = get_required_session_questions(session)
    if required_questions:
        return _question_directive(session, required_questions[0])

    if task_status in {"DELIVERED", "DONE"}:
        return _directive("complete", "The verified result has been delivered.")
    if task_status == "WAITING_FOR_USER":
        return _directive(
            "wait_for_user",
            "A previously recorded blocker still needs user input.",
            should_ask_user=True,
            question=work.open_questions[0] if work.open_questions else "请补充当前阻塞信息。",
        )
    if task_status == "NEEDS_REVIEW":
        return _directive(
            "review_with_user",
            "The latest action failed or verification was uncertain.",
            next_tool="review_update",
        )
    if task_status == "ACTING":
        return _directive(
            "continue_execution",
            "A tool action is still recorded as in progress.",
            requires_confirmation=confirmation_required,
        )
    if task_status == "VERIFYING" or _latest_action_needs_verification(session):
        return _directive(
            "verify_result",
            "Verify the latest successful action before continuing.",
            next_tool="execution_update",
        )
    if _verified_result_is_ready_for_delivery(session):
        return _directive(
            "deliver_result",
            "The latest action is verified and all planned steps are complete.",
            next_tool="execution_update",
        )

    if _needs_screen_refresh(session, user_message):
        return _directive(
            "observe_context",
            "The user referenced the current workspace or the last desktop observation is stale.",
            next_tool="capture_screen",
        )

    resources = status["context_inventory"].get("resources") or []
    if not resources:
        return _directive(
            "observe_context",
            "No concrete work material or current desktop state has been observed yet.",
            next_tool="capture_screen",
        )
    if _has_unstudied_resource(session):
        return _directive(
            "study_material",
            "At least one collected material has only been glanced at.",
            next_tool="study_material",
        )

    if not _has_plan(session) or not work.pending_steps:
        deep_question = _next_unanswered_optional(
            session, deep_questions, "deep_material_question"
        )
        checklist_question = _next_unanswered_optional(
            session, checklist_questions, "checklist_question"
        )
        if deep_question and work.interrupts_remaining() > 0:
            return _optional_question_directive(session, deep_question, "deep_material_question")
        if checklist_question and work.interrupts_remaining() > 0:
            return _optional_question_directive(session, checklist_question, "checklist_question")
        return _directive(
            "plan_task",
            "The task has enough context but no remaining concrete execution plan.",
            next_tool="plan_update",
        )

    return _directive(
        "execute_step",
        f"Execute the next planned step: {work.pending_steps[0]}",
        next_tool="execution_update",
        target=work.pending_steps[0],
        requires_confirmation=confirmation_required,
    )


def _question_directive(session: Any, question: Any, *, waiting: bool = False) -> dict[str, Any]:
    if not waiting:
        record_session_question_asked(session, question.id)
    return _directive(
        "wait_for_user" if waiting else "ask_user",
        question.reason,
        should_ask_user=True,
        question=question.question,
        question_id=question.id,
    )


def _optional_question_directive(session: Any, question: str, prefix: str) -> dict[str, Any]:
    question_id = _optional_question_id(question, prefix)
    session.events.record_assistant_asked(question, correlation_id=question_id)
    return _directive(
        "ask_user",
        "One high-value question can materially improve the execution plan.",
        should_ask_user=True,
        question=question,
        question_id=question_id,
    )


def _pending_question(session: Any) -> dict[str, str] | None:
    policy_questions = get_pending_session_questions(session)
    if policy_questions:
        question = policy_questions[0]
        return {
            "id": question.id,
            "question": question.question,
            "reason": question.reason,
        }
    answered_ids = {
        event.correlation_id
        for event in session.events.get_by_type(ContextEventType.USER_ANSWERED)
        if event.correlation_id
    }
    for event in reversed(session.events.get_by_type(ContextEventType.ASSISTANT_ASKED)):
        if (
            event.correlation_id.startswith(("deep_material_question:", "checklist_question:"))
            and event.correlation_id not in answered_ids
        ):
            return {
                "id": event.correlation_id,
                "question": event.summary,
                "reason": "A previously surfaced high-value question still needs an answer.",
            }
    return None


def _next_unanswered_optional(
    session: Any,
    questions: list[str],
    prefix: str,
) -> str:
    answered_ids = {
        event.correlation_id
        for event in session.events.get_by_type(ContextEventType.USER_ANSWERED)
        if event.correlation_id
    }
    for question in questions:
        if _optional_question_id(question, prefix) not in answered_ids:
            return question
    return ""


def _optional_question_id(question: str, prefix: str) -> str:
    digest = hashlib.sha256(question.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{digest}"


def _directive(
    action: str,
    reason: str,
    *,
    next_tool: str = "",
    target: str = "",
    should_ask_user: bool = False,
    question: str = "",
    question_id: str = "",
    requires_confirmation: bool = False,
) -> dict[str, Any]:
    return {
        "action": action,
        "reason": reason,
        "next_tool": next_tool,
        "target": target,
        "should_ask_user": should_ask_user,
        "question": question,
        "question_id": question_id,
        "requires_confirmation": requires_confirmation,
    }


def _has_unstudied_resource(session: Any) -> bool:
    return any(
        item.source.value
        in {
            "code",
            "dataset",
            "document",
            "file",
            "image",
            "obsidian",
            "pdf",
            "presentation",
            "screen",
            "spreadsheet",
            "webpage",
        }
        and item.depth != IntakeDepth.STUDIED
        for item in session.context.items
    )


def _needs_screen_refresh(session: Any, user_message: str) -> bool:
    message = user_message.strip().lower()
    if _message_requests_screen_observation(message):
        return True

    screen_items = [item for item in session.context.items if item.source.value == "screen"]
    if not screen_items or not message:
        return False
    latest = screen_items[-1].created_at
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - latest).total_seconds() >= 300


def _message_requests_screen_observation(message: str) -> bool:
    normalized = message.strip().lower()
    observation_markers = (
        "看这里",
        "看这个",
        "看一下",
        "看下",
        "当前屏幕",
        "现在屏幕",
        "我打开",
        "刚打开",
        "这个窗口",
        "这里是什么",
        "look here",
        "look at this",
        "current screen",
        "this window",
        "what is this",
    )
    return bool(normalized) and any(marker in normalized for marker in observation_markers)


def _has_plan(session: Any) -> bool:
    return bool(session.events.get_by_type(ContextEventType.PLAN_BUILT))


def _latest_action_needs_verification(session: Any) -> bool:
    for event in reversed(session.events.events):
        if event.event_type == ContextEventType.VERIFICATION_RECORDED:
            return False
        if event.event_type == ContextEventType.TOOL_RESULT_RECORDED:
            return bool(event.payload.get("success"))
        if event.event_type == ContextEventType.TOOL_REQUESTED:
            return False
    return False


def _verified_result_is_ready_for_delivery(session: Any) -> bool:
    if session.work.pending_steps:
        return False
    for event in reversed(session.events.events):
        if event.event_type == ContextEventType.DELIVERY_RECORDED:
            return False
        if event.event_type == ContextEventType.VERIFICATION_RECORDED:
            return bool(event.payload.get("success"))
        if event.event_type in {
            ContextEventType.TOOL_REQUESTED,
            ContextEventType.TOOL_RESULT_RECORDED,
        }:
            return False
    return False
