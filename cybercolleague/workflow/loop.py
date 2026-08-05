"""Workflow loop progress helpers.

NOTE: the ``observation`` stage still counts only context items the user
pushed in through the CLI/API (``add_context``, ``add_reference``,
``open_resource``); a fully active observer that watches the screen and
opened files without being told is still future work. Intake depth is now
tracked per item, so the stage reports ``glanced_count`` (shallow intake
caught during the live talk) vs ``studied_count`` (deep self-reading done
in the DIGESTING phase).
"""

from __future__ import annotations

from typing import Any


STAGE_ORDER = [
    "dialogue",
    "observation",
    "clarification",
    "planning",
    "execution",
    "verification",
    "review",
    "delivery",
]

RESOURCE_SOURCES = {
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
    "terminal",
    "webpage",
}


def build_loop_progress(
    work: Any,
    context_items: list[Any],
    events: list[Any],
) -> dict[str, Any]:
    """Summarize the end-to-end collaborative workflow loop."""
    status_name = _state_name(_raw_value(work, "status"))
    event_counts = _count_events(events)
    execution_checkpoint_count = sum(
        1
        for event in events
        if _value(event, "event_type") == "checkpoint_recorded"
        and not _is_internal_phase_checkpoint(event)
    )
    resource_sources = sorted(
        {
            source
            for source in (_value(item, "source") for item in context_items)
            if source in RESOURCE_SOURCES
        }
    )
    resource_count = sum(
        1
        for item in context_items
        if _value(item, "source") in RESOURCE_SOURCES
    )
    pinned_context_count = sum(
        1
        for item in context_items
        if bool(_value(item, "pinned")) and _value(item, "role") != "goal"
    )
    observation_evidence_count = resource_count + pinned_context_count
    glanced_count = sum(
        1
        for item in context_items
        if _value(item, "source") in RESOURCE_SOURCES
        and _value(item, "depth") == "glanced"
    )
    studied_count = sum(
        1
        for item in context_items
        if _value(item, "source") in RESOURCE_SOURCES
        and _value(item, "depth") == "studied"
    )
    required_open_questions = status_name == "NEEDS_CLARIFICATION"

    stages = [
        _stage(
            "dialogue",
            event_counts.get("goal_updated", 0)
            + event_counts.get("user_said", 0)
            + event_counts.get("user_answered", 0),
            complete=bool(_value(work, "goal")),
            attention=not bool(_value(work, "goal")),
            reason="The assistant needs a user goal before it can collaborate.",
        ),
        _stage(
            "observation",
            observation_evidence_count,
            complete=observation_evidence_count > 0,
            attention=observation_evidence_count == 0,
            reason="The assistant has not recorded important user context or a file, screen, webpage, image, document, or similar work artifact yet.",
            details={
                "sources": resource_sources,
                "pinned_context_count": pinned_context_count,
                "glanced_count": glanced_count,
                "studied_count": studied_count,
            },
        ),
        _stage(
            "clarification",
            event_counts.get("assistant_asked", 0)
            + event_counts.get("user_answered", 0),
            complete=not required_open_questions,
            attention=required_open_questions,
            reason="There are still blocking questions before autonomous execution is safe.",
        ),
        _stage(
            "planning",
            event_counts.get("plan_built", 0),
            complete=event_counts.get("plan_built", 0) > 0,
            attention=False,
            reason="The workflow should keep a concrete next step.",
        ),
        _stage(
            "execution",
            event_counts.get("tool_requested", 0)
            + event_counts.get("tool_result_recorded", 0)
            + execution_checkpoint_count,
            complete=bool(_value(work, "completed_steps")),
            attention=status_name == "ACTING",
            reason="A requested action is still in progress.",
        ),
        _stage(
            "verification",
            event_counts.get("verification_recorded", 0),
            complete=event_counts.get("verification_recorded", 0) > 0,
            attention=status_name == "VERIFYING",
            reason="The latest action should be checked before review or delivery.",
        ),
        _stage(
            "review",
            event_counts.get("review_recorded", 0),
            complete=event_counts.get("review_recorded", 0) > 0
            and status_name != "NEEDS_REVIEW",
            attention=status_name == "NEEDS_REVIEW",
            reason="A result needs user review or correction before continuing.",
        ),
        _stage(
            "delivery",
            event_counts.get("delivery_recorded", 0),
            complete=event_counts.get("delivery_recorded", 0) > 0
            or status_name in {"DELIVERED", "DONE"},
            attention=False,
            reason="No user-facing delivery has been recorded yet.",
        ),
    ]
    current_stage = _current_stage(status_name, stages)

    return {
        "stage_order": STAGE_ORDER,
        "current_stage": current_stage,
        "next_stage": (
            ""
            if status_name in {"DELIVERED", "DONE"}
            else _next_incomplete_stage(stages)
        ),
        "stages": stages,
        "missing_stages": [
            stage["name"] for stage in stages
            if stage["state"] == "missing"
        ],
        "attention_stages": [
            stage["name"] for stage in stages
            if stage["state"] == "needs_attention"
        ],
        "resource_sources": resource_sources,
        "resource_count": resource_count,
        "pinned_context_count": pinned_context_count,
    }


def _stage(
    name: str,
    evidence_count: int,
    *,
    complete: bool,
    attention: bool,
    reason: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if attention:
        state = "needs_attention"
    elif complete:
        state = "done"
    elif evidence_count > 0:
        state = "in_progress"
    else:
        state = "missing"
    return {
        "name": name,
        "state": state,
        "evidence_count": evidence_count,
        "reason": reason if state in {"missing", "needs_attention"} else "",
        "details": details or {},
    }


def _current_stage(status_name: str, stages: list[dict[str, Any]]) -> str:
    by_status = {
        "NEEDS_CLARIFICATION": "clarification",
        "READY_TO_ACT": "execution",
        "ACTING": "execution",
        "VERIFYING": "verification",
        "NEEDS_REVIEW": "review",
        "WAITING_FOR_USER": "review",
        "DELIVERED": "delivery",
        "DONE": "delivery",
    }
    if status_name in by_status:
        return by_status[status_name]
    return _next_incomplete_stage(stages) or "dialogue"


def _next_incomplete_stage(stages: list[dict[str, Any]]) -> str:
    for stage in stages:
        if stage["state"] != "done":
            return stage["name"]
    return "delivery"


def _count_events(events: list[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        event_type = _value(event, "event_type")
        if event_type:
            counts[event_type] = counts.get(event_type, 0) + 1
    return counts


def _is_internal_phase_checkpoint(event: Any) -> bool:
    payload = _raw_value(event, "payload") or {}
    return bool(payload.get("brain_phase")) or payload.get("phase") == "digestion_start"


def _value(item: Any, key: str) -> Any:
    value = _raw_value(item, key)
    if hasattr(value, "value"):
        return value.value
    return value


def _raw_value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _state_name(value: Any) -> str:
    if hasattr(value, "name"):
        return value.name
    return str(value or "")
