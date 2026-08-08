"""Execution readiness scoring from enriched information checklists.

Maps checklist slots to weighted readiness dimensions, computes a 0-100
score, and enforces hard gates that must all be satisfied before autonomous
execution can begin.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .information_checklist import InformationChecklist, SlotStatus


# ---- Dimension definitions ----


@dataclass
class ReadinessDimension:
    """One weighted dimension for execution readiness scoring."""

    key: str
    label: str
    weight: int  # out of 100 total
    slot_keys: list[str] = field(default_factory=list)


DEFAULT_DIMENSIONS = [
    ReadinessDimension("goal_scope", "目标、范围与选题", 15),
    ReadinessDimension("hard_requirements", "硬性要求与交付格式", 15),
    ReadinessDimension("technical_approach", "技术方案与关键内容", 15),
    ReadinessDimension("input_environment", "输入、环境与依赖", 10),
    ReadinessDimension("ui_visual_reference", "前端、图表和交互参考", 10),
    ReadinessDimension("correctness_verification", "正确性与验收方案", 15),
    ReadinessDimension("time_budget_permissions", "时间、预算、权限与复用边界", 10),
    ReadinessDimension("risk_conflict_stop", "风险、冲突与停止条件", 10),
]

DEFAULT_HARD_GATES = [
    "goal_scope",
    "hard_requirements",
    "correctness_verification",
    "time_budget_permissions",
]

# Default mapping from common checklist keys to readiness dimensions.
DEFAULT_KEY_TO_DIMENSION: dict[str, str] = {
    "goal": "goal_scope",
    "expected_output": "goal_scope",
    "current_state": "goal_scope",
    "constraint": "hard_requirements",
    "requirement": "hard_requirements",
    "deliverable": "hard_requirements",
    "technical_approach": "technical_approach",
    "algorithm": "technical_approach",
    "method": "technical_approach",
    "data_source": "input_environment",
    "dataset": "input_environment",
    "environment": "input_environment",
    "dependency": "input_environment",
    "ui_design": "ui_visual_reference",
    "chart": "ui_visual_reference",
    "visual_style": "ui_visual_reference",
    "frontend": "ui_visual_reference",
    "correctness": "correctness_verification",
    "verification": "correctness_verification",
    "testing": "correctness_verification",
    "acceptance": "correctness_verification",
    "deadline": "time_budget_permissions",
    "budget": "time_budget_permissions",
    "permission": "time_budget_permissions",
    "risk": "risk_conflict_stop",
    "conflict": "risk_conflict_stop",
    "stop_condition": "risk_conflict_stop",
}


@dataclass
class ReadinessResult:
    """Scored readiness assessment for a task."""

    total_score: float  # 0-100
    dimension_scores: dict[str, float]  # dimension_key -> 0-100
    hard_gates_passed: bool
    failed_gates: list[str]
    is_ready: bool  # total >= 95 AND hard gates passed
    summary: str


def score_readiness(
    checklist: InformationChecklist,
    *,
    dimensions: list[ReadinessDimension] | None = None,
    hard_gates: list[str] | None = None,
    key_to_dimension: dict[str, str] | None = None,
) -> ReadinessResult:
    """Score execution readiness from an information checklist.

    Scoring rules per slot:
      CONFIRMED / FILLED -> 100% of slot contribution
      PARTIAL            -> 50%
      UNKNOWN / CONFLICTED / EMPTY -> 0%
    """
    dimensions = dimensions or DEFAULT_DIMENSIONS
    hard_gates = hard_gates or DEFAULT_HARD_GATES
    key_to_dimension = key_to_dimension or DEFAULT_KEY_TO_DIMENSION

    # Build slot -> dimension mapping
    slot_dimension: dict[str, str] = {}
    for slot in checklist.slots:
        dim_key = key_to_dimension.get(slot.key)
        if dim_key:
            slot_dimension[slot.key] = dim_key

    # Score each dimension independently
    dim_scores: dict[str, float] = {}
    dim_slot_count: dict[str, int] = {}

    for slot in checklist.slots:
        dim_key = slot_dimension.get(slot.key)
        if dim_key is None:
            continue
        dim_slot_count[dim_key] = dim_slot_count.get(dim_key, 0) + 1

        status_score = _status_to_score(slot.status)
        dim_scores[dim_key] = dim_scores.get(dim_key, 0.0) + status_score

    # Normalize each dimension to 0-100
    for dim_key in list(dim_scores.keys()):
        slot_count = dim_slot_count.get(dim_key, 1)
        dim_scores[dim_key] = (dim_scores[dim_key] / slot_count) * 100.0

    # Ensure all defined dimensions appear (even if 0)
    for dim in dimensions:
        if dim.key not in dim_scores:
            dim_scores[dim.key] = 0.0

    # Weighted total
    weight_map = {dim.key: dim.weight for dim in dimensions}
    total = 0.0
    total_weight = 0
    for dim_key, score in dim_scores.items():
        w = weight_map.get(dim_key, 0)
        total += score * w
        total_weight += w
    if total_weight > 0:
        total = total / total_weight

    # Hard gate check
    failed_gates = [gate for gate in hard_gates if dim_scores.get(gate, 0.0) < 100.0]
    hard_gates_passed = len(failed_gates) == 0

    # Readiness determination
    is_ready = total >= 95.0 and hard_gates_passed

    # Summary
    summary = _build_summary(total, failed_gates, checklist)

    return ReadinessResult(
        total_score=round(total, 1),
        dimension_scores=dim_scores,
        hard_gates_passed=hard_gates_passed,
        failed_gates=failed_gates,
        is_ready=is_ready,
        summary=summary,
    )


def _status_to_score(status: SlotStatus) -> float:
    """Convert a slot status to a 0-1 score."""
    if status in {SlotStatus.CONFIRMED, SlotStatus.FILLED}:
        return 1.0
    if status == SlotStatus.PARTIAL:
        return 0.5
    return 0.0


def _build_summary(
    total: float, failed_gates: list[str], checklist: InformationChecklist
) -> str:
    """Build a human-readable readiness summary."""
    if total >= 95.0 and not failed_gates:
        return "执行准备度达标，可以自动开始工作。"

    parts: list[str] = []
    if total < 95.0:
        parts.append(f"执行准备度 {total:.0f}%，低于 95% 门槛。")
    if failed_gates:
        gate_labels = {
            "goal_scope": "目标与范围",
            "hard_requirements": "硬性要求",
            "correctness_verification": "验收方案",
            "time_budget_permissions": "时间/预算/权限",
        }
        labels = [gate_labels.get(g, g) for g in failed_gates]
        parts.append(f"硬门槛未通过：{'、'.join(labels)}。")

    missing_items = [s.description for s in checklist.missing()]
    if missing_items:
        parts.append(f"仍需确认：{'；'.join(missing_items[:3])}。")
    return " ".join(parts)


__all__ = [
    "DEFAULT_DIMENSIONS",
    "DEFAULT_HARD_GATES",
    "DEFAULT_KEY_TO_DIMENSION",
    "ReadinessDimension",
    "ReadinessResult",
    "score_readiness",
]
