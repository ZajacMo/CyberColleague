"""Assistant-facing guidance derived from workflow state."""

from __future__ import annotations

from typing import Any

from .execution_boundary import (
    DEFAULT_DIMENSION,
    requires_confirmation as _boundary_requires_confirmation,
)


def build_workflow_guidance(
    *,
    status: str,
    next_step_title: str = "",
    known_facts: dict[str, Any] | None = None,
    blocking_questions: list[dict[str, Any]] | None = None,
    clarification_summary: dict[str, Any] | None = None,
    context_inventory: dict[str, Any] | None = None,
    progress_summary: dict[str, Any] | None = None,
    loop_progress: dict[str, Any] | None = None,
    action_readiness: dict[str, Any] | None = None,
    pending_action_dimension: str = DEFAULT_DIMENSION,
    interrupts_remaining: int | None = None,
) -> dict[str, Any]:
    """Build a concrete next move for an assistant or UI surface."""
    known_facts = known_facts or {}
    blocking_questions = blocking_questions or []
    clarification_summary = clarification_summary or {}
    context_inventory = context_inventory or {}
    progress_summary = progress_summary or {}
    loop_progress = loop_progress or {}
    action_readiness = action_readiness or {}
    execution_boundary = known_facts.get("execution_boundary", "")
    execution_boundary_display = _format_boundary_display(execution_boundary)
    requires_confirmation = _boundary_requires_confirmation(
        execution_boundary,
        dimension=pending_action_dimension,
    )
    budget_exhausted = (
        interrupts_remaining is not None and interrupts_remaining <= 0
    )

    if status in {"DELIVERED", "DONE"}:
        return _guidance(
            "complete",
            "Work has already been delivered.",
            "",
            ["terminal_status"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if status == "WAITING_FOR_USER":
        return _guidance(
            "wait_for_user",
            "Wait for the user to provide the missing input.",
            "你方便补充一下刚才卡住的信息吗？",
            ["waiting_for_user"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if blocking_questions or clarification_summary.get("has_blockers"):
        question = _next_question(blocking_questions, clarification_summary)
        if not budget_exhausted or _has_high_cost_question(
            blocking_questions, clarification_summary
        ):
            return _guidance(
                "ask_user",
                "Ask the highest-priority blocking clarification question.",
                question or "我还缺一个关键信息，能补充一下吗？",
                ["clarification_required"],
                execution_boundary=execution_boundary_display,
                requires_confirmation=requires_confirmation,
            )

    if status == "NEEDS_REVIEW":
        return _guidance(
            "review_with_user",
            "Explain the failed or uncertain result and ask the user how to proceed.",
            "这一步结果需要你确认：你希望我修正、重试、接受当前结果，还是先暂停？",
            ["needs_review"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if status == "VERIFYING":
        return _guidance(
            "verify_result",
            "Verify the latest action before continuing.",
            "",
            ["verification_required"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if context_inventory.get("unresolved_reference_ids") and not budget_exhausted:
        resource = _first_unresolved_resource(context_inventory)
        return _guidance(
            "clarify_reference",
            build_resource_role_action(resource),
            build_resource_role_question(resource),
            ["unresolved_reference_roles"],
            suggested_target=resource,
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if context_inventory.get("resource_followups") and not budget_exhausted:
        resource = _first_resource_followup(context_inventory)
        return _guidance(
            "ask_resource_detail",
            "Ask what matters in the opened material before using it.",
            resource.get("question", "") or build_resource_role_question(resource),
            ["resource_detail_missing"],
            suggested_target=resource,
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if _needs_observation(loop_progress) and not budget_exhausted:
        return _guidance(
            "observe_context",
            "Record the important screen, file, webpage, image, document, or user context before acting.",
            "你现在最希望我先看哪份材料或哪个窗口？",
            ["observation_missing"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if _needs_verification(progress_summary):
        return _guidance(
            "verify_result",
            "Check the latest successful action before delivering or continuing.",
            "",
            ["successful_action_unverified"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if _ready_to_deliver(progress_summary):
        return _guidance(
            "deliver_result",
            "Summarize the verified result for the user.",
            "",
            ["verified_not_delivered"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    if action_readiness.get("recommended_focus") == "continue_execution":
        return _guidance(
            "continue_execution",
            "Continue the in-progress action.",
            "",
            ["action_in_progress"],
            execution_boundary=execution_boundary_display,
            requires_confirmation=requires_confirmation,
        )

    return _guidance(
        "execute_step",
        f"Execute the next workflow step: {next_step_title or 'choose a concrete action'}.",
        "",
        ["ready_to_act"],
        execution_boundary=execution_boundary_display,
        requires_confirmation=requires_confirmation,
    )


def build_next_action_summary(
    guidance: dict[str, Any],
    action_readiness: dict[str, Any],
) -> dict[str, Any]:
    """Build a compact, stable summary of the next assistant move."""
    target = guidance.get("suggested_target") or {}
    action_plan = guidance.get("action_plan") or []
    conversation_prompt = guidance.get("conversation_prompt") or {}
    first_step = action_plan[0] if action_plan else {}
    target_label = target.get("title") or target.get("uri_or_path") or target.get("id") or ""
    return {
        "intent": guidance.get("primary_intent", ""),
        "priority": guidance.get("priority", "normal"),
        "execution_risk": guidance.get("execution_risk", "low"),
        "readiness_score": action_readiness.get("readiness_score", 0),
        "can_act": action_readiness.get("can_act", False),
        "recommended_focus": action_readiness.get("recommended_focus", ""),
        "target": target_label,
        "target_source": target.get("source", ""),
        "first_step_kind": first_step.get("kind", ""),
        "conversation_mode": conversation_prompt.get("mode", ""),
        "requires_user_input": guidance.get("should_ask_user", False),
        "requires_confirmation": guidance.get("requires_confirmation", False),
    }


def _guidance(
    primary_intent: str,
    suggested_action: str,
    suggested_question: str,
    rationale_codes: list[str],
    *,
    suggested_target: dict[str, Any] | None = None,
    execution_boundary: str = "",
    requires_confirmation: bool = False,
) -> dict[str, Any]:
    display_message = _display_message(
        primary_intent,
        suggested_action=suggested_action,
        suggested_question=suggested_question,
        suggested_target=suggested_target or {},
    )
    return {
        "primary_intent": primary_intent,
        "priority": _priority_for_intent(primary_intent),
        "execution_risk": _execution_risk_for_intent(
            primary_intent,
            requires_confirmation=requires_confirmation,
        ),
        "suggested_action": suggested_action,
        "suggested_question": suggested_question,
        "display_message": display_message,
        "conversation_prompt": _conversation_prompt(
            primary_intent,
            display_message=display_message,
            suggested_action=suggested_action,
            suggested_question=suggested_question,
            suggested_target=suggested_target or {},
            requires_confirmation=requires_confirmation,
        ),
        "decision_options": _decision_options(
            primary_intent,
            suggested_target=suggested_target or {},
        ),
        "rationale_codes": rationale_codes,
        "should_ask_user": bool(suggested_question),
        "suggested_target": suggested_target or {},
        "inspection_hints": build_resource_inspection_hints(suggested_target or {}),
        "execution_boundary": execution_boundary,
        "requires_confirmation": requires_confirmation,
        "action_plan": _build_action_plan(
            primary_intent,
            suggested_action=suggested_action,
            suggested_question=suggested_question,
            suggested_target=suggested_target or {},
            requires_confirmation=requires_confirmation,
        ),
    }


def _has_high_cost_question(
    blocking_questions: list[dict[str, Any]],
    clarification_summary: dict[str, Any],
) -> bool:
    """Return True when any blocking question is too important to defer."""
    for question in blocking_questions:
        if str(question.get("interrupt_cost", "medium")).lower() == "high":
            return True
    next_question = clarification_summary.get("next_question") or {}
    if str(next_question.get("interrupt_cost", "medium")).lower() == "high":
        return True
    return False


def _next_question(
    blocking_questions: list[dict[str, Any]],
    clarification_summary: dict[str, Any],
) -> str:
    if blocking_questions:
        return str(blocking_questions[0].get("question", ""))
    next_question = clarification_summary.get("next_question") or {}
    return str(next_question.get("question", ""))


def _priority_for_intent(primary_intent: str) -> str:
    if primary_intent in {"ask_user", "review_with_user", "wait_for_user"}:
        return "critical"
    if primary_intent in {"clarify_reference", "ask_resource_detail", "verify_result"}:
        return "high"
    if primary_intent == "complete":
        return "done"
    return "normal"


def _execution_risk_for_intent(
    primary_intent: str,
    *,
    requires_confirmation: bool,
) -> str:
    if primary_intent in {
        "ask_user",
        "ask_resource_detail",
        "clarify_reference",
        "review_with_user",
        "wait_for_user",
    }:
        return "user_input_required"
    if primary_intent in {"execute_step", "continue_execution"} and requires_confirmation:
        return "confirmation_required"
    if primary_intent in {"verify_result", "deliver_result", "complete"}:
        return "low"
    if primary_intent in {"execute_step", "continue_execution"}:
        return "tool_or_file_change"
    return "low"


def _display_message(
    primary_intent: str,
    *,
    suggested_action: str,
    suggested_question: str,
    suggested_target: dict[str, Any],
) -> str:
    target_label = (
        suggested_target.get("title")
        or suggested_target.get("uri_or_path")
        or suggested_target.get("id", "")
    )
    if primary_intent == "clarify_reference" and target_label:
        return f"先确认 {target_label} 在任务里的作用。"
    if primary_intent == "ask_resource_detail" and target_label:
        return f"先问清楚 {target_label} 里最关键的信息。"
    if primary_intent == "ask_user":
        return suggested_question or "先向用户补齐关键信息。"
    if primary_intent == "review_with_user":
        return "先和用户复核当前结果，再决定继续方式。"
    if primary_intent == "verify_result":
        return "先验证上一步结果，再继续推进。"
    if primary_intent == "deliver_result":
        return "可以交付已验证的结果。"
    if primary_intent == "execute_step":
        return "可以进入下一步执行。"
    if primary_intent == "complete":
        return "当前工作已经交付完成。"
    return suggested_action


def _decision_options(
    primary_intent: str,
    *,
    suggested_target: dict[str, Any],
) -> list[dict[str, str]]:
    source = suggested_target.get("source", "")
    if primary_intent in {"clarify_reference", "ask_resource_detail"}:
        if source == "pdf":
            return [
                {"id": "core_evidence", "label": "核心依据"},
                {"id": "background", "label": "背景材料"},
                {"id": "extract_section", "label": "提取部分内容"},
            ]
        if source == "document":
            return [
                {"id": "summarize", "label": "总结内容"},
                {"id": "edit", "label": "按它修改"},
                {"id": "requirements", "label": "作为要求"},
            ]
        if source == "image":
            return [
                {"id": "result_chart", "label": "结果图"},
                {"id": "error_screenshot", "label": "问题截图"},
                {"id": "extract_visible_info", "label": "读出信息"},
            ]
        if source == "code":
            return [
                {"id": "modify", "label": "需要修改"},
                {"id": "inspect", "label": "需要检查"},
                {"id": "reference_only", "label": "仅作参考"},
            ]
        return [
            {"id": "important_context", "label": "重要上下文"},
            {"id": "reference_only", "label": "仅作参考"},
            {"id": "ignore_for_now", "label": "暂时忽略"},
        ]
    if primary_intent == "review_with_user":
        return [
            {"id": "approved", "label": "接受当前结果"},
            {"id": "changes_requested", "label": "需要修改"},
            {"id": "blocked", "label": "先暂停"},
        ]
    if primary_intent == "ask_user":
        return [
            {"id": "answer_now", "label": "现在回答"},
            {"id": "show_material", "label": "先展示资料"},
            {"id": "defer", "label": "稍后再说"},
        ]
    return []


def _conversation_prompt(
    primary_intent: str,
    *,
    display_message: str,
    suggested_action: str,
    suggested_question: str,
    suggested_target: dict[str, Any],
    requires_confirmation: bool,
) -> dict[str, str]:
    if suggested_question:
        expected_reply = "User answer to the requested clarification."
        save_as = "workflow_context"
        if primary_intent in {"ask_resource_detail", "clarify_reference"}:
            expected_reply = "Resource role, key detail, or how the material should guide the task."
            save_as = "resource_context"
        return {
            "mode": "ask",
            "utterance": suggested_question,
            "expected_reply": expected_reply,
            "save_as": save_as,
        }
    if primary_intent in {"execute_step", "continue_execution"} and requires_confirmation:
        return {
            "mode": "confirm",
            "utterance": "我已经知道下一步要做什么。开始改文件或运行工具前，你确认我继续吗？",
            "expected_reply": "Approval, restriction, or changed execution boundary.",
            "save_as": "execution_boundary",
        }
    if primary_intent == "wait_for_user":
        return {
            "mode": "wait",
            "utterance": display_message or suggested_action,
            "expected_reply": "Missing user input.",
            "save_as": "workflow_context",
        }
    target_label = (
        suggested_target.get("title")
        or suggested_target.get("uri_or_path")
        or suggested_target.get("id", "")
    )
    utterance = display_message or suggested_action
    if target_label and primary_intent in {"verify_result", "deliver_result"}:
        utterance = f"{utterance} 相关材料：{target_label}"
    return {
        "mode": "inform",
        "utterance": utterance,
        "expected_reply": "",
        "save_as": "",
    }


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


def _format_boundary_display(execution_boundary: Any) -> str:
    """Render a boundary value as a stable string for handoff/UI surfaces."""
    if isinstance(execution_boundary, dict):
        items = sorted(execution_boundary.items())
        return ", ".join(f"{dimension}: {mode}" for dimension, mode in items)
    return str(execution_boundary or "").strip()


def _build_action_plan(
    primary_intent: str,
    *,
    suggested_action: str,
    suggested_question: str,
    suggested_target: dict[str, Any],
    requires_confirmation: bool,
) -> list[dict[str, str]]:
    if primary_intent in {"ask_resource_detail", "clarify_reference"}:
        target_label = (
            suggested_target.get("title")
            or suggested_target.get("uri_or_path")
            or suggested_target.get("id", "resource")
        )
        return [
            {
                "kind": "ask_user",
                "description": suggested_question or suggested_action,
            },
            {
                "kind": "update_context_item",
                "description": f"Save the user's answer back onto {target_label}.",
                "target_id": str(suggested_target.get("id", "")),
            },
            {
                "kind": "advance_workflow",
                "description": "Recompute the next action after the material context is updated.",
            },
        ]
    if primary_intent in {"ask_user", "review_with_user"}:
        return [
            {
                "kind": "ask_user",
                "description": suggested_question or suggested_action,
            },
            {
                "kind": "record_answer",
                "description": "Record the user's answer as workflow context.",
            },
            {
                "kind": "advance_workflow",
                "description": "Recompute the next action after the answer is saved.",
            },
        ]
    if primary_intent == "observe_context":
        return [
            {
                "kind": "observe",
                "description": "Capture the relevant screen, file, webpage, or user-provided context.",
            },
            {
                "kind": "classify_context",
                "description": "Mark the observed material by source, role, and importance.",
            },
        ]
    if primary_intent in {"execute_step", "continue_execution"}:
        plan = []
        if requires_confirmation:
            plan.append(
                {
                    "kind": "request_confirmation",
                    "description": "Confirm the concrete action with the user before changing files or running tools.",
                }
            )
        plan.append(
            {
                "kind": "execute",
                "description": suggested_action,
            }
        )
        plan.append(
            {
                "kind": "verify",
                "description": "Check the result before reporting progress.",
            }
        )
        return plan
    if primary_intent == "verify_result":
        return [
            {
                "kind": "verify",
                "description": suggested_action,
            },
            {
                "kind": "record_verification",
                "description": "Record the evidence and whether the result passed.",
            },
        ]
    if primary_intent == "deliver_result":
        return [
            {
                "kind": "summarize",
                "description": "Summarize the verified result and any remaining work.",
            },
            {
                "kind": "record_delivery",
                "description": "Mark the workflow delivery once the user-facing result is ready.",
            },
        ]
    if primary_intent == "wait_for_user":
        return [
            {
                "kind": "wait",
                "description": "Do not execute more work until the user provides the missing input.",
            }
        ]
    return [
        {
            "kind": "none",
            "description": suggested_action,
        }
    ]


def _first_unresolved_resource(context_inventory: dict[str, Any]) -> dict[str, Any]:
    unresolved_ids = set(context_inventory.get("unresolved_reference_ids") or [])
    unresolved_resources = context_inventory.get("unresolved_resources") or []
    if unresolved_resources:
        return unresolved_resources[-1]
    resources = context_inventory.get("resources") or []
    for resource in resources:
        if resource.get("id") in unresolved_ids:
            return resource
    if resources:
        return resources[-1]
    return {}


def _first_resource_followup(context_inventory: dict[str, Any]) -> dict[str, Any]:
    followups = context_inventory.get("resource_followups") or []
    if followups:
        return followups[-1]
    return {}


def build_resource_role_action(resource: Any) -> str:
    """Build a source-specific action for clarifying a resource role."""
    source = _resource_value(resource, "source") or "resource"
    label = _resource_label(resource)
    if source == "pdf":
        return f"Ask how the PDF {label} should be used before relying on it."
    if source == "document":
        return f"Ask whether the document {label} should be summarized, edited, or used as instructions."
    if source == "image":
        return f"Ask whether the image {label} is evidence, a result to inspect, or a problem screenshot."
    if source == "webpage":
        return f"Ask what information or action matters on the webpage {label}."
    if source == "code":
        return f"Ask whether the code file {label} should be modified, inspected, or used as reference."
    if source == "dataset":
        return f"Ask what question the dataset {label} should answer."
    if source == "spreadsheet":
        return f"Ask what values, tables, or calculations matter in the spreadsheet {label}."
    return f"Ask how the resource {label} should be used in this task."


def build_resource_role_question(resource: Any) -> str:
    """Build a source-specific question for clarifying a resource role."""
    source = _resource_value(resource, "source")
    label = _resource_label(resource, default="这份资料")
    if source == "pdf":
        return f"{label} 是核心依据、背景材料，还是只需要我提取其中某一部分？"
    if source == "document":
        return f"{label} 是让我总结内容、按它改写文档，还是当作任务要求来遵守？"
    if source == "image":
        return f"{label} 是结果图、问题截图，还是需要我从图里读出具体信息？"
    if source == "webpage":
        return f"{label} 里最重要的是哪部分信息，还是需要我在页面上完成某个操作？"
    if source == "code":
        return f"{label} 是需要我修改的代码，还是只作为参考来理解当前实现？"
    if source == "dataset":
        return f"{label} 主要要回答什么问题，或者我应该先检查哪些字段？"
    if source == "spreadsheet":
        return f"{label} 里哪些表格、数值或公式最重要？"
    return f"{label} 在这个任务里主要起什么作用？"


def build_resource_inspection_hints(resource: Any) -> list[str]:
    """Build source-specific hints for inspecting a resource."""
    source = _resource_value(resource, "source")
    if source == "pdf":
        return [
            "Identify the paper section or page range the user cares about.",
            "Separate core claims from background context.",
        ]
    if source == "document":
        return [
            "Check whether the document is requirements, draft content, or reference material.",
            "Look for headings, TODOs, decisions, and requested output format.",
        ]
    if source == "image":
        return [
            "Decide whether the image is evidence, a result chart, or an error screenshot.",
            "Extract visible labels, values, errors, or UI state before acting.",
        ]
    if source == "webpage":
        return [
            "Identify the page section, data, or control the user wants to use.",
            "Distinguish information lookup from an action the assistant should perform.",
        ]
    if source == "code":
        return [
            "Find the relevant entry points, tests, and ownership boundaries.",
            "Decide whether to inspect, modify, or only use the file as reference.",
        ]
    if source == "dataset":
        return [
            "Inspect schema, row count, missing values, and key fields.",
            "Ask what question or metric the dataset should support.",
        ]
    if source == "spreadsheet":
        return [
            "Identify the relevant sheet, table, formulas, and output cells.",
            "Ask which numbers or calculations should be trusted or changed.",
        ]
    return []


def _resource_label(resource: Any, *, default: str = "resource") -> str:
    title = (
        _resource_value(resource, "title")
        or _resource_value(resource, "uri_or_path")
        or _resource_value(resource, "id")
    )
    if not title:
        return default
    return str(title)


def _resource_value(resource: Any, key: str) -> Any:
    if resource is None:
        return ""
    if isinstance(resource, dict):
        return resource.get(key, "")
    value = getattr(resource, key, "")
    if hasattr(value, "value"):
        return value.value
    return value
