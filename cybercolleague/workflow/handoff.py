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
        "interrupt_budget": next_action.get("interrupt_budget", 0),
        "interrupts_used": next_action.get("interrupts_used", 0),
        "interrupts_remaining": next_action.get("interrupts_remaining", 0),
        "known_facts": work.get("known_facts", {}),
        "can_act": next_action.get("can_act", False),
        "should_ask_user": next_action.get("should_ask_user", True),
        "next_step": next_action.get("next_step"),
        "next_step_title": next_action.get("next_step_title", ""),
        "blocking_questions": next_action.get("blocking_questions", []),
        "clarification_summary": next_action.get("clarification_summary", {}),
        "context_inventory": next_action.get("context_inventory", {}),
        "progress_summary": next_action.get("progress_summary", {}),
        "loop_progress": next_action.get("loop_progress", {}),
        "action_readiness": next_action.get("action_readiness", {}),
        "workflow_guidance": next_action.get("workflow_guidance", {}),
        "next_action_summary": next_action.get("next_action_summary", {}),
        "workflow_health": next_action.get("workflow_health", {}),
        "pinned_context": pinned_context,
        "recent_context": recent_context,
        "recent_activity": recent_activity,
        "activity_summary": _build_activity_summary(recent_activity),
        "agent_context": next_action.get("agent_context", ""),
    }
    handoff["operator_brief"] = _build_operator_brief(handoff)
    handoff["handoff_prompt"] = _build_handoff_prompt(handoff)
    return handoff


def _build_activity_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    latest_by_type: dict[str, str] = {}
    event_counts: dict[str, int] = {}
    for event in events:
        event_type = event.get("event_type", "")
        if not event_type:
            continue
        event_counts[event_type] = event_counts.get(event_type, 0) + 1
        latest_by_type[event_type] = event.get("summary", "")
    return {
        "event_count": len(events),
        "event_counts": event_counts,
        "latest_user_answer": latest_by_type.get("user_answered", ""),
        "latest_checkpoint": latest_by_type.get("checkpoint_recorded", ""),
        "latest_context_update": latest_by_type.get("user_marked_important", ""),
        "latest_tool_result": latest_by_type.get("tool_result_recorded", ""),
        "latest_review": latest_by_type.get("review_recorded", ""),
    }


def _build_operator_brief(handoff: dict[str, Any]) -> str:
    guidance = handoff.get("workflow_guidance") or {}
    readiness = handoff.get("action_readiness") or {}
    health = handoff.get("workflow_health") or {}
    loop = handoff.get("loop_progress") or {}
    parts = [
        f"Goal: {handoff.get('goal') or 'unknown'}",
        f"Status: {handoff.get('status') or 'unknown'}",
    ]
    if guidance:
        parts.append(
            f"Next: {guidance.get('display_message') or guidance.get('suggested_action') or 'unknown'}"
        )
        parts.append(f"Intent: {guidance.get('primary_intent', 'unknown')}")
        parts.append(f"Risk: {guidance.get('execution_risk', 'low')}")
    if readiness.get("blockers"):
        parts.append(f"Blockers: {', '.join(readiness['blockers'])}")
    if readiness.get("warnings"):
        parts.append(f"Warnings: {', '.join(readiness['warnings'])}")
    if health:
        parts.append(
            f"Health: {health.get('state', 'unknown')}/{health.get('score', 0)}"
        )
    if loop.get("current_stage"):
        parts.append(f"Stage: {loop['current_stage']}")
    return _clip_text(" | ".join(parts), limit=600)


def _build_handoff_prompt(handoff: dict[str, Any]) -> str:
    lines = [
        f"Goal: {handoff['goal'] or 'unknown'}",
        f"Status: {handoff['status'] or 'unknown'}",
        f"Can act: {handoff['can_act']}",
        f"Next step: {handoff['next_step_title'] or 'unknown'}",
    ]

    if handoff.get("operator_brief"):
        lines.append("Operator brief:")
        lines.append(f"- {handoff['operator_brief']}")

    if handoff.get("next_action_summary"):
        summary = handoff["next_action_summary"]
        lines.append("Next action summary:")
        lines.append(f"- Intent: {summary.get('intent', 'unknown')}")
        lines.append(f"- Priority: {summary.get('priority', 'normal')}")
        lines.append(f"- Readiness score: {summary.get('readiness_score', 0)}")
        lines.append(f"- First step: {summary.get('first_step_kind', 'unknown')}")
        if summary.get("target"):
            lines.append(f"- Target: {summary['target']}")

    if handoff.get("workflow_health"):
        health = handoff["workflow_health"]
        lines.append("Workflow health:")
        lines.append(f"- State: {health.get('state', 'unknown')}")
        lines.append(f"- Score: {health.get('score', 0)}")
        if health.get("reasons"):
            lines.append(f"- Reasons: {', '.join(health['reasons'])}")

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

    if handoff["action_readiness"]:
        readiness = handoff["action_readiness"]
        lines.append("Action readiness:")
        lines.append(f"- Recommended focus: {readiness.get('recommended_focus', 'unknown')}")
        lines.append(f"- Readiness score: {readiness.get('readiness_score', 0)}")
        if readiness.get("blockers"):
            lines.append(f"- Blockers: {', '.join(readiness['blockers'])}")
        if readiness.get("warnings"):
            lines.append(f"- Warnings: {', '.join(readiness['warnings'])}")

    if handoff["workflow_guidance"]:
        guidance = handoff["workflow_guidance"]
        lines.append("Workflow guidance:")
        lines.append(f"- Intent: {guidance.get('primary_intent', 'unknown')}")
        lines.append(f"- Priority: {guidance.get('priority', 'normal')}")
        lines.append(f"- Execution risk: {guidance.get('execution_risk', 'low')}")
        if guidance.get("display_message"):
            lines.append(f"- Display message: {guidance['display_message']}")
        lines.append(f"- Suggested action: {guidance.get('suggested_action', '')}")
        if guidance.get("conversation_prompt"):
            prompt = guidance["conversation_prompt"]
            lines.append(f"- Conversation mode: {prompt.get('mode', 'inform')}")
            lines.append(f"- Say to user: {prompt.get('utterance', '')}")
        if guidance.get("execution_boundary"):
            lines.append(f"- Execution boundary: {guidance['execution_boundary']}")
        if guidance.get("requires_confirmation"):
            lines.append("- Requires confirmation: true")
        target = guidance.get("suggested_target") or {}
        if target:
            target_label = target.get("title") or target.get("uri_or_path") or target.get("id")
            lines.append(f"- Suggested target: {target.get('source', 'resource')} {target_label}")
        if guidance.get("inspection_hints"):
            lines.append("- Inspection hints:")
            lines.extend(
                f"  - {hint}"
                for hint in guidance["inspection_hints"]
            )
        if guidance.get("suggested_question"):
            lines.append(f"- Suggested question: {guidance['suggested_question']}")
        if guidance.get("decision_options"):
            option_labels = [
                option.get("label", "")
                for option in guidance["decision_options"]
                if option.get("label")
            ]
            lines.append(f"- Decision options: {', '.join(option_labels)}")
        if guidance.get("rationale_codes"):
            lines.append(f"- Rationale: {', '.join(guidance['rationale_codes'])}")
        if guidance.get("action_plan"):
            lines.append("- Action plan:")
            lines.extend(
                f"  - {step.get('kind', '')}: {step.get('description', '')}"
                for step in guidance["action_plan"]
            )

    if handoff["context_inventory"]:
        inventory = handoff["context_inventory"]
        lines.append("Context inventory:")
        lines.append(f"- Total context items: {inventory.get('total', 0)}")
        lines.append(f"- Resources: {inventory.get('resource_count', 0)}")
        if inventory.get("observed_source_groups"):
            lines.append(
                f"- Observed source groups: {', '.join(inventory['observed_source_groups'])}"
            )
        if inventory.get("missing_common_source_groups"):
            lines.append(
                f"- Missing common source groups: {', '.join(inventory['missing_common_source_groups'])}"
            )
        followups = inventory.get("resource_followups") or []
        if followups:
            lines.append("- Resource followups:")
            lines.extend(
                f"  - {item.get('title') or item.get('uri_or_path') or item.get('id', '')}: {item.get('question', '')}"
                for item in followups
            )
        unresolved = inventory.get("unresolved_reference_ids") or []
        if unresolved:
            lines.append(f"- Unresolved reference roles: {', '.join(unresolved)}")
        unresolved_resources = inventory.get("unresolved_resources") or []
        if unresolved_resources:
            labels = [
                resource.get("title") or resource.get("uri_or_path") or resource.get("id", "")
                for resource in unresolved_resources
            ]
            lines.append(f"- Unresolved resources: {', '.join(label for label in labels if label)}")

    if handoff["progress_summary"]:
        progress = handoff["progress_summary"]
        lines.append("Progress summary:")
        lines.append(f"- Checkpoints: {progress.get('checkpoint_count', 0)}")
        lines.append(f"- Verifications: {progress.get('verification_count', 0)}")
        lines.append(f"- Tool results: {progress.get('successful_tool_count', 0)} successful, {progress.get('failed_tool_count', 0)} failed")
        latest_checkpoint = progress.get("latest_checkpoint")
        if latest_checkpoint:
            lines.append(f"- Latest checkpoint: {_clip_text(latest_checkpoint.get('summary', ''))}")
        latest_verification = progress.get("latest_verification")
        if latest_verification:
            lines.append(f"- Latest verification: {_clip_text(latest_verification.get('summary', ''))}")
        latest_review = progress.get("latest_review")
        if latest_review:
            lines.append(f"- Latest review: {_clip_text(latest_review.get('summary', ''))}")
        latest_delivery = progress.get("latest_delivery")
        if latest_delivery:
            lines.append(f"- Latest delivery: {_clip_text(latest_delivery.get('summary', ''))}")
        latest_tool_result = progress.get("latest_tool_result")
        if latest_tool_result:
            lines.append(f"- Latest tool result: {_clip_text(latest_tool_result.get('summary', ''))}")

    if handoff["loop_progress"]:
        loop = handoff["loop_progress"]
        lines.append("Workflow loop:")
        lines.append(f"- Current stage: {loop.get('current_stage', 'unknown')}")
        lines.append(f"- Next incomplete stage: {loop.get('next_stage', 'unknown')}")
        if loop.get("attention_stages"):
            lines.append(f"- Needs attention: {', '.join(loop['attention_stages'])}")
        if loop.get("missing_stages"):
            lines.append(f"- Missing stages: {', '.join(loop['missing_stages'])}")
        if loop.get("resource_sources"):
            lines.append(f"- Observed sources: {', '.join(loop['resource_sources'])}")

    if handoff["pinned_context"]:
        lines.append("Pinned context:")
        for item in handoff["pinned_context"]:
            title = item.get("title") or item.get("source", "context")
            lines.append(f"- {title}: {_clip_text(item.get('content', ''))}")

    if handoff["recent_activity"]:
        summary = handoff.get("activity_summary") or {}
        if summary:
            lines.append("Activity summary:")
            lines.append(f"- Recent events: {summary.get('event_count', 0)}")
            if summary.get("latest_checkpoint"):
                lines.append(f"- Latest checkpoint: {summary['latest_checkpoint']}")
            if summary.get("latest_context_update"):
                lines.append(f"- Latest context update: {summary['latest_context_update']}")
            if summary.get("latest_tool_result"):
                lines.append(f"- Latest tool result: {summary['latest_tool_result']}")
            if summary.get("latest_review"):
                lines.append(f"- Latest review: {summary['latest_review']}")
        lines.append("Recent activity:")
        for event in handoff["recent_activity"]:
            lines.append(
                f"- {event.get('event_type', '')}: {_clip_text(event.get('summary', ''))}"
            )

    return "\n".join(lines)


def _clip_text(text: Any, *, limit: int = 240) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: limit - 3].rstrip() + "..."
