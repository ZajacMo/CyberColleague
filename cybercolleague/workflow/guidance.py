"""Assistant-facing guidance derived from workflow state."""

from __future__ import annotations

from typing import Any


def build_workflow_guidance(
    *,
    status: str,
    next_step_title: str = "",
    blocking_questions: list[dict[str, Any]] | None = None,
    clarification_summary: dict[str, Any] | None = None,
    context_inventory: dict[str, Any] | None = None,
    progress_summary: dict[str, Any] | None = None,
    loop_progress: dict[str, Any] | None = None,
    action_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a concrete next move for an assistant or UI surface."""
    blocking_questions = blocking_questions or []
    clarification_summary = clarification_summary or {}
    context_inventory = context_inventory or {}
    progress_summary = progress_summary or {}
    loop_progress = loop_progress or {}
    action_readiness = action_readiness or {}

    if status in {"DELIVERED", "DONE"}:
        return _guidance(
            "complete",
            "Work has already been delivered.",
            "",
            ["terminal_status"],
        )

    if status == "WAITING_FOR_USER":
        return _guidance(
            "wait_for_user",
            "Wait for the user to provide the missing input.",
            "你方便补充一下刚才卡住的信息吗？",
            ["waiting_for_user"],
        )

    if blocking_questions or clarification_summary.get("has_blockers"):
        question = _next_question(blocking_questions, clarification_summary)
        return _guidance(
            "ask_user",
            "Ask the highest-priority blocking clarification question.",
            question or "我还缺一个关键信息，能补充一下吗？",
            ["clarification_required"],
        )

    if status == "NEEDS_REVIEW":
        return _guidance(
            "review_with_user",
            "Explain the failed or uncertain result and ask the user how to proceed.",
            "这一步结果需要你确认：你希望我修正、重试、接受当前结果，还是先暂停？",
            ["needs_review"],
        )

    if status == "VERIFYING":
        return _guidance(
            "verify_result",
            "Verify the latest action before continuing.",
            "",
            ["verification_required"],
        )

    if context_inventory.get("unresolved_reference_ids"):
        return _guidance(
            "clarify_reference",
            "Ask how the unresolved resource should be used in this task.",
            "你刚才给我的资料在这个任务里主要起什么作用？",
            ["unresolved_reference_roles"],
        )

    if _needs_observation(loop_progress):
        return _guidance(
            "observe_context",
            "Record the important screen, file, webpage, image, document, or user context before acting.",
            "你现在最希望我先看哪份材料或哪个窗口？",
            ["observation_missing"],
        )

    if _needs_verification(progress_summary):
        return _guidance(
            "verify_result",
            "Check the latest successful action before delivering or continuing.",
            "",
            ["successful_action_unverified"],
        )

    if _ready_to_deliver(progress_summary):
        return _guidance(
            "deliver_result",
            "Summarize the verified result for the user.",
            "",
            ["verified_not_delivered"],
        )

    if action_readiness.get("recommended_focus") == "continue_execution":
        return _guidance(
            "continue_execution",
            "Continue the in-progress action.",
            "",
            ["action_in_progress"],
        )

    return _guidance(
        "execute_step",
        f"Execute the next workflow step: {next_step_title or 'choose a concrete action'}.",
        "",
        ["ready_to_act"],
    )


def _guidance(
    primary_intent: str,
    suggested_action: str,
    suggested_question: str,
    rationale_codes: list[str],
) -> dict[str, Any]:
    return {
        "primary_intent": primary_intent,
        "suggested_action": suggested_action,
        "suggested_question": suggested_question,
        "rationale_codes": rationale_codes,
        "should_ask_user": bool(suggested_question),
    }


def _next_question(
    blocking_questions: list[dict[str, Any]],
    clarification_summary: dict[str, Any],
) -> str:
    if blocking_questions:
        return str(blocking_questions[0].get("question", ""))
    next_question = clarification_summary.get("next_question") or {}
    return str(next_question.get("question", ""))


def _needs_observation(loop_progress: dict[str, Any]) -> bool:
    return "observation" in set(loop_progress.get("attention_stages") or [])


def _needs_verification(progress_summary: dict[str, Any]) -> bool:
    return (
        progress_summary.get("successful_tool_count", 0) > 0
        and progress_summary.get("verification_count", 0) == 0
        and not progress_summary.get("delivered")
    )


def _ready_to_deliver(progress_summary: dict[str, Any]) -> bool:
    return (
        progress_summary.get("verification_count", 0) > 0
        and progress_summary.get("failed_verification_count", 0) == 0
        and not progress_summary.get("delivered")
    )
