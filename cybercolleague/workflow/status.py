"""Status view helpers for workflow sessions."""

from __future__ import annotations

from typing import Any

from .clarification_policy import (
    get_active_session_questions,
    get_pending_session_questions,
    get_required_session_questions,
)
from .guidance import build_resource_role_question, build_workflow_guidance
from .loop import build_loop_progress
from .session import WorkflowSession


def build_workflow_status(session: WorkflowSession) -> dict[str, Any]:
    """Build a compact status view without mutating the workflow."""
    active_questions = get_active_session_questions(session, record_events=False)
    required_questions = get_required_session_questions(session)
    pending_questions = get_pending_session_questions(session)
    pinned_items = session.context.get_pinned_items()
    clarification_summary = build_clarification_summary(
        active_questions,
        required_questions=required_questions,
        pending_questions=pending_questions,
    )
    context_inventory = build_context_inventory(session.context.items)
    progress_summary = build_progress_summary(
        session.work,
        session.events.events,
    )
    loop_progress = build_loop_progress(
        session.work,
        session.context.items,
        session.events.events,
    )
    status_name = session.work.status.name
    action_readiness = build_action_readiness(
        turn_kind=_turn_kind_for_status(status_name),
        workflow_status=status_name,
        clarification_summary=clarification_summary,
        context_inventory=context_inventory,
        progress_summary=progress_summary,
    )
    workflow_guidance = build_workflow_guidance(
        status=status_name,
        known_facts=session.work.known_facts,
        blocking_questions=[
            _question_to_dict(question) for question in required_questions
        ],
        clarification_summary=clarification_summary,
        context_inventory=context_inventory,
        progress_summary=progress_summary,
        loop_progress=loop_progress,
        action_readiness=action_readiness,
        interrupts_remaining=session.work.interrupts_remaining(),
    )
    workflow_health = build_workflow_health(
        action_readiness=action_readiness,
        context_inventory=context_inventory,
        progress_summary=progress_summary,
        loop_progress=loop_progress,
    )

    return {
        "session_id": session.work.id,
        "goal": session.work.goal,
        "status": status_name,
        "interrupt_budget": session.work.interrupt_budget,
        "interrupts_used": session.work.interrupts_used,
        "interrupts_remaining": session.work.interrupts_remaining(),
        "known_facts": session.work.known_facts,
        "active_questions": [_question_to_dict(question) for question in active_questions],
        "required_questions": [_question_to_dict(question) for question in required_questions],
        "pending_questions": [_question_to_dict(question) for question in pending_questions],
        "clarification_summary": clarification_summary,
        "context_inventory": context_inventory,
        "progress_summary": progress_summary,
        "loop_progress": loop_progress,
        "action_readiness": action_readiness,
        "workflow_guidance": workflow_guidance,
        "workflow_health": workflow_health,
        "context_count": len(session.context.items),
        "pinned_context_count": len(pinned_items),
        "event_count": len(session.events.events),
        "latest_events": [
            event.to_dict()
            for event in session.events.get_recent(5)
        ],
    }


def _turn_kind_for_status(status_name: str) -> str:
    if status_name == "READY_TO_ACT":
        return "ready_to_act"
    if status_name == "NEEDS_CLARIFICATION":
        return "needs_clarification"
    if status_name == "NEW":
        return "needs_goal"
    return status_name.lower()


def build_action_readiness(
    *,
    turn_kind: str,
    workflow_status: str = "",
    clarification_summary: dict[str, Any],
    context_inventory: dict[str, Any],
    progress_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a compact readiness view for deciding whether an agent can act."""
    blockers = []
    warnings = []
    progress_summary = progress_summary or {}

    if clarification_summary.get("has_blockers"):
        blockers.append("clarification_required")
    if context_inventory.get("total", 0) == 0:
        blockers.append("no_context")
    if context_inventory.get("unresolved_reference_ids"):
        warnings.append("unresolved_reference_roles")
    if context_inventory.get("resource_followups"):
        warnings.append("resource_detail_missing")
    if progress_summary.get("failed_tool_count", 0) > 0:
        warnings.append("failed_tool_results")
    if progress_summary.get("failed_verification_count", 0) > 0:
        warnings.append("failed_verifications")

    terminal_statuses = {"DELIVERED", "DONE"}
    can_act = (
        turn_kind == "ready_to_act"
        and workflow_status not in terminal_statuses
        and workflow_status != "NEEDS_REVIEW"
        and not blockers
    )

    if workflow_status in terminal_statuses:
        recommended_focus = "done"
    elif workflow_status == "NEEDS_REVIEW":
        recommended_focus = "review_with_user"
    elif workflow_status == "WAITING_FOR_USER":
        recommended_focus = "wait_for_user"
    elif workflow_status == "VERIFYING":
        recommended_focus = "verify_result"
    elif workflow_status == "ACTING":
        recommended_focus = "continue_execution"
    elif blockers:
        recommended_focus = "ask_user"
    elif warnings:
        recommended_focus = "clarify_or_observe"
    else:
        recommended_focus = "execute_next_step"

    return {
        "can_act": can_act,
        "readiness_score": _readiness_score(
            can_act=can_act,
            blockers=blockers,
            warnings=warnings,
            workflow_status=workflow_status,
        ),
        "blockers": blockers,
        "warnings": warnings,
        "recommended_focus": recommended_focus,
    }


def build_workflow_health(
    *,
    action_readiness: dict[str, Any],
    context_inventory: dict[str, Any],
    progress_summary: dict[str, Any],
    loop_progress: dict[str, Any],
) -> dict[str, Any]:
    """Summarize overall workflow health for UI and agent routing."""
    blockers = list(action_readiness.get("blockers") or [])
    warnings = list(action_readiness.get("warnings") or [])
    reasons = []
    state = "in_progress"

    if action_readiness.get("recommended_focus") == "done":
        state = "done"
        reasons.append("workflow_delivered")
    elif blockers:
        state = "blocked"
        reasons.extend(blockers)
    elif progress_summary.get("needs_review"):
        state = "review"
        reasons.append("needs_review")
    elif context_inventory.get("resource_followups"):
        state = "needs_context"
        reasons.append("resource_detail_missing")
    elif action_readiness.get("can_act"):
        state = "ready"
        reasons.append("ready_to_execute")
    elif context_inventory.get("resource_count", 0) == 0:
        state = "needs_context"
        reasons.append("no_observed_materials")

    if warnings:
        reasons.extend(warnings)
    if context_inventory.get("resource_count", 0) == 0 and state == "ready":
        reasons.append("no_observed_materials")
    if loop_progress.get("attention_stages"):
        reasons.extend(loop_progress["attention_stages"])

    return {
        "state": state,
        "score": _workflow_health_score(
            readiness_score=action_readiness.get("readiness_score", 0),
            state=state,
            warnings=warnings,
            attention_stages=list(loop_progress.get("attention_stages") or []),
        ),
        "reasons": _dedupe(reasons),
        "next_stage": loop_progress.get("next_stage", ""),
    }


def _readiness_score(
    *,
    can_act: bool,
    blockers: list[str],
    warnings: list[str],
    workflow_status: str,
) -> int:
    if workflow_status in {"DELIVERED", "DONE"}:
        return 100
    if workflow_status in {"NEEDS_REVIEW", "WAITING_FOR_USER"}:
        return 25
    if blockers:
        return max(0, 40 - (len(blockers) - 1) * 10)
    if can_act and not warnings:
        return 90
    if can_act:
        return max(55, 80 - len(warnings) * 10)
    return 50


def _workflow_health_score(
    *,
    readiness_score: int,
    state: str,
    warnings: list[str],
    attention_stages: list[str],
) -> int:
    if state == "done":
        return 100
    if state == "blocked":
        return min(readiness_score, 40)
    if state == "review":
        return min(readiness_score, 55)
    penalty = len(warnings) * 5 + len(attention_stages) * 5
    return max(0, min(95, readiness_score - penalty))


def _dedupe(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def build_progress_summary(work: Any, events: list[Any]) -> dict[str, Any]:
    """Summarize workflow progress, checkpoints, and tool outcomes."""
    checkpoints = [
        event for event in events
        if _event_value(event, "event_type") == "checkpoint_recorded"
    ]
    verifications = [
        event for event in events
        if _event_value(event, "event_type") == "verification_recorded"
    ]
    deliveries = [
        event for event in events
        if _event_value(event, "event_type") == "delivery_recorded"
    ]
    reviews = [
        event for event in events
        if _event_value(event, "event_type") == "review_recorded"
    ]
    tool_requests = [
        event for event in events
        if _event_value(event, "event_type") == "tool_requested"
    ]
    tool_results = [
        event for event in events
        if _event_value(event, "event_type") == "tool_result_recorded"
    ]
    failed_tool_results = [
        event for event in tool_results
        if _event_payload(event).get("success") is False
        or _event_value(event, "status") == "error"
    ]
    failed_verifications = [
        event for event in verifications
        if _event_payload(event).get("success") is False
        or _event_value(event, "status") == "needs_review"
    ]
    successful_tool_results = [
        event for event in tool_results
        if event not in failed_tool_results
    ]
    latest_checkpoint = checkpoints[-1] if checkpoints else None
    latest_verification = verifications[-1] if verifications else None
    latest_delivery = deliveries[-1] if deliveries else None
    latest_review = reviews[-1] if reviews else None
    status_name = _state_name(_work_value(work, "status"))

    return {
        "completed_steps": list(_work_value(work, "completed_steps") or []),
        "pending_steps": list(_work_value(work, "pending_steps") or []),
        "checkpoint_count": len(checkpoints),
        "latest_checkpoint": _event_to_summary(latest_checkpoint),
        "verification_count": len(verifications),
        "failed_verification_count": len(failed_verifications),
        "latest_verification": _event_to_summary(latest_verification),
        "review_count": len(reviews),
        "latest_review": _event_to_summary(latest_review),
        "latest_review_decision": _event_payload(latest_review).get("decision", ""),
        "delivered": bool(deliveries),
        "latest_delivery": _event_to_summary(latest_delivery),
        "tool_request_count": len(tool_requests),
        "successful_tool_count": len(successful_tool_results),
        "failed_tool_count": len(failed_tool_results),
        "latest_tool_result": _event_to_summary(tool_results[-1] if tool_results else None),
        "needs_review": status_name == "NEEDS_REVIEW",
    }


def build_context_inventory(items: list[Any], *, limit: int = 8) -> dict[str, Any]:
    """Summarize context resources by source, role, and action relevance."""
    source_counts: dict[str, int] = {}
    source_groups: dict[str, int] = {}
    role_counts: dict[str, int] = {}
    resources = []
    resource_followups = []
    unresolved_reference_ids = []
    unresolved_resources = []
    pinned_ids = []
    high_priority_ids = []

    for item in items:
        source = _item_value(item, "source")
        role = _item_value(item, "role")
        item_id = _item_value(item, "id")
        pinned = bool(_item_value(item, "pinned"))
        importance = _item_value(item, "importance")

        source_counts[source] = source_counts.get(source, 0) + 1
        source_group = _source_group(source)
        source_groups[source_group] = source_groups.get(source_group, 0) + 1
        role_counts[role] = role_counts.get(role, 0) + 1

        resource_summary = None
        if source not in {"user_speech", "user_text", "unknown"}:
            resource_summary = {
                "id": item_id,
                "title": _item_value(item, "title"),
                "source": source,
                "role": role,
                "uri_or_path": _item_value(item, "uri_or_path"),
                "importance": importance,
                "pinned": pinned,
                "source_group": source_group,
                "capture_hint": _source_capture_hint(source),
                "has_user_note": _resource_has_user_note(item),
            }
            resources.append(resource_summary)
            if _resource_needs_followup(item, role=role):
                resource_followups.append(
                    {
                        **resource_summary,
                        "question": build_resource_role_question(resource_summary),
                    }
                )

        if role == "reference":
            unresolved_reference_ids.append(item_id)
            if resource_summary:
                unresolved_resources.append(resource_summary)
        if pinned:
            pinned_ids.append(item_id)
        if pinned or importance in {"high", "critical"}:
            high_priority_ids.append(item_id)

    return {
        "total": len(items),
        "resource_count": len(resources),
        "pinned_count": len(pinned_ids),
        "source_counts": source_counts,
        "source_groups": source_groups,
        "observed_source_groups": sorted(
            group for group, count in source_groups.items()
            if group != "dialogue" and count > 0
        ),
        "missing_common_source_groups": _missing_common_source_groups(source_groups),
        "role_counts": role_counts,
        "resources": resources[-limit:] if limit > 0 else resources,
        "resource_followups": (
            resource_followups[-limit:] if limit > 0 else resource_followups
        ),
        "unresolved_resources": (
            unresolved_resources[-limit:] if limit > 0 else unresolved_resources
        ),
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


def _source_group(source: str) -> str:
    if source in {"user_speech", "user_text"}:
        return "dialogue"
    if source in {"pdf", "document", "presentation", "obsidian", "file"}:
        return "documents"
    if source in {"image", "screen"}:
        return "visual"
    if source == "webpage":
        return "web"
    if source in {"code", "dataset", "spreadsheet"}:
        return "code_data"
    if source == "terminal":
        return "runtime"
    return "other"


def _missing_common_source_groups(source_groups: dict[str, int]) -> list[str]:
    common_groups = ["documents", "visual", "web", "code_data"]
    return [
        group for group in common_groups
        if source_groups.get(group, 0) == 0
    ]


def _source_capture_hint(source: str) -> str:
    hints = {
        "pdf": "Capture title, key sections, figures, and the user's stated relevance.",
        "document": "Capture title, current section, requirements, and decisions the user points out.",
        "presentation": "Capture deck title, slide numbers, claims, and open questions.",
        "image": "Capture visible content, labels, result meaning, and what the user wants compared.",
        "screen": "Capture active app, visible state, and what the user says matters on screen.",
        "webpage": "Capture URL, page purpose, selected facts, and whether the page is a source of truth.",
        "code": "Capture path, component responsibility, current failure or intended change.",
        "dataset": "Capture path, schema or columns, sample meaning, and known quality issues.",
        "spreadsheet": "Capture workbook/sheet name, important columns, formulas, and target analysis.",
        "terminal": "Capture command, exit status, relevant output, and next debugging implication.",
        "obsidian": "Capture note title, linked project area, and user-highlighted durable facts.",
    }
    return hints.get(source, "Capture what it is, why it matters, and how it should guide the task.")


def _resource_needs_followup(item: Any, *, role: str) -> bool:
    if role == "reference":
        return True
    if _resource_has_user_note(item):
        return False
    content = str(_item_value(item, "content") or "").strip()
    return len(content) < 24


def _resource_has_user_note(item: Any) -> bool:
    content = str(_item_value(item, "content") or "")
    return "User note:" in content


def _work_value(work: Any, field_name: str) -> Any:
    if isinstance(work, dict):
        return work.get(field_name, "")
    return getattr(work, field_name, "")


def _state_name(value: Any) -> str:
    if hasattr(value, "name"):
        return str(value.name)
    return str(value or "")


def _event_value(event: Any, field_name: str) -> Any:
    if isinstance(event, dict):
        return event.get(field_name, "")
    value = getattr(event, field_name, "")
    if hasattr(value, "value"):
        return value.value
    return value


def _event_payload(event: Any) -> dict[str, Any]:
    if event is None:
        return {}
    if isinstance(event, dict):
        return event.get("payload", {})
    return getattr(event, "payload", {})


def _event_to_summary(event: Any | None) -> dict[str, Any] | None:
    if event is None:
        return None
    created_at = _event_value(event, "created_at")
    if hasattr(created_at, "isoformat"):
        created_at = created_at.isoformat()
    return {
        "id": _event_value(event, "id"),
        "event_type": _event_value(event, "event_type"),
        "summary": _event_value(event, "summary"),
        "status": _event_value(event, "status"),
        "created_at": created_at,
    }


def _question_to_dict(question) -> dict[str, Any]:
    if isinstance(question, dict):
        return question

    return {
        "id": question.id,
        "question": question.question,
        "reason": question.reason,
        "required": question.required,
        "answer_type": question.answer_type.value,
        "interrupt_cost": question.interrupt_cost.value,
    }
