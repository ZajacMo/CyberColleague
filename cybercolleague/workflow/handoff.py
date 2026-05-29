"""Helpers for building compact workflow handoff packages."""

from __future__ import annotations

from typing import Any


def build_workflow_handoff(
    snapshot: dict[str, Any],
    next_action: dict[str, Any],
    *,
    activity_limit: int = 10,
    context_limit: int = 8,
) -> dict[str, Any]:
    """Build the compact state an agent needs before taking the next step."""
    work = snapshot.get("work", {})
    context = snapshot.get("context", {})
    events = snapshot.get("events", {})
    context_items = context.get("items", [])
    event_items = events.get("events", [])

    pinned_context = [
        item for item in context_items
        if item.get("pinned")
    ][:context_limit]
    recent_context = context_items[-context_limit:] if context_limit > 0 else context_items
    recent_activity = event_items[-activity_limit:] if activity_limit > 0 else event_items

    handoff = {
        "session_id": work.get("id", ""),
        "goal": work.get("goal", ""),
        "status": work.get("status", ""),
        "known_facts": work.get("known_facts", {}),
        "can_act": next_action.get("can_act", False),
        "should_ask_user": next_action.get("should_ask_user", True),
        "next_step": next_action.get("next_step"),
        "next_step_title": next_action.get("next_step_title", ""),
        "blocking_questions": next_action.get("blocking_questions", []),
        "clarification_summary": next_action.get("clarification_summary", {}),
        "pinned_context": pinned_context,
        "recent_context": recent_context,
        "recent_activity": recent_activity,
        "agent_context": next_action.get("agent_context", ""),
    }
    handoff["handoff_prompt"] = _build_handoff_prompt(handoff)
    return handoff


def _build_handoff_prompt(handoff: dict[str, Any]) -> str:
    lines = [
        f"Goal: {handoff['goal'] or 'unknown'}",
        f"Status: {handoff['status'] or 'unknown'}",
        f"Can act: {handoff['can_act']}",
        f"Next step: {handoff['next_step_title'] or 'unknown'}",
    ]

    if handoff["known_facts"]:
        lines.append("Known facts:")
        lines.extend(
            f"- {key}: {value}"
            for key, value in handoff["known_facts"].items()
        )

    if handoff["blocking_questions"]:
        lines.append("Blocking questions:")
        lines.extend(
            f"- {question.get('id', '')}: {question.get('question', '')}"
            for question in handoff["blocking_questions"]
        )

    if handoff["pinned_context"]:
        lines.append("Pinned context:")
        for item in handoff["pinned_context"]:
            title = item.get("title") or item.get("source", "context")
            lines.append(f"- {title}: {item.get('content', '')}")

    if handoff["recent_activity"]:
        lines.append("Recent activity:")
        for event in handoff["recent_activity"]:
            lines.append(
                f"- {event.get('event_type', '')}: {event.get('summary', '')}"
            )

    return "\n".join(lines)
