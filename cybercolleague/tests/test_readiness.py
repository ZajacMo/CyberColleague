"""Tests for execution readiness scoring."""

from __future__ import annotations

from cybercolleague.workflow.information_checklist import (
    InformationChecklist,
    InfoSlot,
    SlotStatus,
)
from cybercolleague.workflow.readiness import (
    score_readiness,
)


def test_all_confirmed_scores_100():
    """All mapped slots CONFIRMED -> score 100, ready."""
    checklist = InformationChecklist(
        goal="Build dashboard",
        slots=[
            InfoSlot(
                key="goal", status=SlotStatus.CONFIRMED, value="Dashboard", description="Goal"
            ),
            InfoSlot(
                key="constraint",
                status=SlotStatus.CONFIRMED,
                value="Python",
                description="Constraints",
            ),
            InfoSlot(
                key="algorithm",
                status=SlotStatus.CONFIRMED,
                value="Transformer",
                description="Method",
            ),
            InfoSlot(
                key="dataset", status=SlotStatus.CONFIRMED, value="ImageNet", description="Data"
            ),
            InfoSlot(key="frontend", status=SlotStatus.CONFIRMED, value="React", description="UI"),
            InfoSlot(
                key="verification",
                status=SlotStatus.CONFIRMED,
                value="Run tests",
                description="Verification",
            ),
            InfoSlot(
                key="deadline", status=SlotStatus.CONFIRMED, value="Friday", description="Deadline"
            ),
            InfoSlot(key="risk", status=SlotStatus.CONFIRMED, value="Low", description="Risk"),
        ],
    )
    result = score_readiness(checklist)
    assert result.is_ready
    assert result.total_score == 100.0
    assert result.hard_gates_passed
    assert result.failed_gates == []


def test_all_unknown_scores_0():
    """All slots UNKNOWN -> score 0, not ready."""
    checklist = InformationChecklist(
        slots=[InfoSlot(key="goal", status=SlotStatus.UNKNOWN, description="Goal")]
    )
    result = score_readiness(checklist)
    assert result.total_score == 0.0
    assert not result.is_ready
    assert not result.hard_gates_passed


def test_partial_scores_50_percent():
    """PARTIAL slots contribute 50% of their dimension weight."""
    checklist = InformationChecklist(
        goal="Test",
        slots=[
            InfoSlot(
                key="goal", status=SlotStatus.PARTIAL, value="Something vague", description="Goal"
            ),
            InfoSlot(
                key="constraint",
                status=SlotStatus.CONFIRMED,
                value="Python",
                description="Constraints",
            ),
        ],
    )
    result = score_readiness(checklist)
    # goal_scope: goal=PARTIAL(0.5*100=50), hard_requirements: constraint=CONFIRMED(1*100=100)
    # Total = (50*15 + 100*15) / 100 = (750+1500)/100 = 22.5... wait let me recalculate
    # Actually the total is weighted average: sum(score*dim_weight)/sum(weights)
    # goal_scope=50 (weight 15), hard_requirements=100 (weight 15)
    # All other dimensions=0 (weights 10,10,15,10,10 respectively)
    # total = (50*15+100*15+0*15+0*10+0*10+0*15+0*10+0*10)/100 = (750+1500)/100 = 22.5
    assert result.total_score == 22.5
    assert not result.is_ready


def test_hard_gate_fails_even_with_high_score():
    """Total may be high, but a failed hard gate blocks readiness."""
    from cybercolleague.workflow.readiness import ReadinessDimension

    custom_dims = [
        ReadinessDimension("goal_scope", "Goal", 50),
        ReadinessDimension("correctness_verification", "Verify", 50),
    ]
    custom_gates = ["correctness_verification"]
    custom_mapping = {
        "goal": "goal_scope",
        "verification": "correctness_verification",
    }
    checklist = InformationChecklist(
        goal="Test",
        slots=[
            InfoSlot(key="goal", status=SlotStatus.CONFIRMED, value="Goal", description="Goal"),
            InfoSlot(
                key="verification",
                status=SlotStatus.PARTIAL,
                value="Maybe tests",
                description="Verification",
            ),
        ],
    )
    result = score_readiness(
        checklist,
        dimensions=custom_dims,
        hard_gates=custom_gates,
        key_to_dimension=custom_mapping,
    )
    # goal_scope=100*(50/100)=50, correctness=50*(50/100)=25, total=75
    # hard gate correctness_verification is PARTIAL (50%) < 100 -> fails
    assert "correctness_verification" in result.failed_gates
    assert not result.hard_gates_passed
    assert not result.is_ready


def test_complete_readiness_with_all_gates():
    """All hard gate dimensions at 100% and total >= 95."""
    checklist = InformationChecklist(
        goal="Test",
        slots=[
            InfoSlot(key="goal", status=SlotStatus.CONFIRMED, value="Goal", description="Goal"),
            InfoSlot(key="constraint", status=SlotStatus.CONFIRMED, value="Req", description="Req"),
            InfoSlot(key="algorithm", status=SlotStatus.CONFIRMED, value="X", description="Method"),
            InfoSlot(key="dataset", status=SlotStatus.CONFIRMED, value="Y", description="Data"),
            InfoSlot(key="frontend", status=SlotStatus.CONFIRMED, value="Z", description="UI"),
            InfoSlot(
                key="verification", status=SlotStatus.CONFIRMED, value="Tests", description="Verify"
            ),
            InfoSlot(
                key="deadline", status=SlotStatus.CONFIRMED, value="Fri", description="Deadline"
            ),
            InfoSlot(key="risk", status=SlotStatus.CONFIRMED, value="Low", description="Risk"),
        ],
    )
    result = score_readiness(checklist)
    assert result.is_ready
    assert result.hard_gates_passed
    assert result.total_score == 100.0


def test_conflicted_scores_0():
    """CONFLICTED status scores 0."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="goal", status=SlotStatus.CONFLICTED, value="X", description="Goal"),
        ]
    )
    result = score_readiness(checklist)
    assert result.dimension_scores["goal_scope"] == 0.0


def test_filled_legacy_treated_as_confirmed():
    """FILLED (legacy) treated same as CONFIRMED."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="goal", status=SlotStatus.FILLED, value="Goal", description="Goal"),
            InfoSlot(key="constraint", status=SlotStatus.FILLED, value="Req", description="Req"),
            InfoSlot(key="algorithm", status=SlotStatus.FILLED, value="X", description="Method"),
            InfoSlot(key="dataset", status=SlotStatus.FILLED, value="Y", description="Data"),
            InfoSlot(key="frontend", status=SlotStatus.FILLED, value="Z", description="UI"),
            InfoSlot(
                key="verification", status=SlotStatus.FILLED, value="Verify", description="Verify"
            ),
            InfoSlot(
                key="deadline", status=SlotStatus.FILLED, value="Deadline", description="Deadline"
            ),
            InfoSlot(key="risk", status=SlotStatus.FILLED, value="Low", description="Risk"),
        ]
    )
    result = score_readiness(checklist)
    assert result.is_ready
    assert result.total_score == 100.0


def test_unmapped_dimensions_score_0():
    """Dimensions with no mapped slots score 0 and drag total down."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="goal", status=SlotStatus.CONFIRMED, value="Goal", description="Goal"),
        ]
    )
    result = score_readiness(checklist)
    # Only goal_scope has a mapped slot -> 100. All other dimensions -> 0.
    # total = 100*15/100 = 15.0
    assert result.total_score == 15.0
    assert not result.is_ready


def test_summary_mentions_failed_gates():
    """Summary includes which hard gates failed."""
    checklist = InformationChecklist(
        slots=[InfoSlot(key="goal", status=SlotStatus.UNKNOWN, description="Goal")]
    )
    result = score_readiness(checklist)
    assert "硬门槛" in result.summary
    assert "目标与范围" in result.summary


def test_summary_when_ready():
    """Summary is positive when ready."""
    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="goal", status=SlotStatus.CONFIRMED, value="X", description="Goal"),
            InfoSlot(key="constraint", status=SlotStatus.CONFIRMED, value="Y", description="Req"),
            InfoSlot(key="algorithm", status=SlotStatus.CONFIRMED, value="A", description="Method"),
            InfoSlot(key="dataset", status=SlotStatus.CONFIRMED, value="B", description="Data"),
            InfoSlot(key="frontend", status=SlotStatus.CONFIRMED, value="C", description="UI"),
            InfoSlot(
                key="verification", status=SlotStatus.CONFIRMED, value="Z", description="Verify"
            ),
            InfoSlot(
                key="deadline", status=SlotStatus.CONFIRMED, value="W", description="Deadline"
            ),
            InfoSlot(key="risk", status=SlotStatus.CONFIRMED, value="Low", description="Risk"),
        ]
    )
    result = score_readiness(checklist)
    assert "达标" in result.summary


def test_custom_dimensions_and_gates():
    """Custom dimension definitions and hard gates are respected."""
    from cybercolleague.workflow.readiness import ReadinessDimension

    custom_dims = [
        ReadinessDimension("custom_a", "Custom A", 50),
        ReadinessDimension("custom_b", "Custom B", 50),
    ]
    custom_gates = ["custom_a"]
    custom_mapping = {"my_slot": "custom_a", "other_slot": "custom_b"}

    checklist = InformationChecklist(
        slots=[
            InfoSlot(key="my_slot", status=SlotStatus.CONFIRMED, value="A", description="A"),
            InfoSlot(key="other_slot", status=SlotStatus.UNKNOWN, description="B"),
        ]
    )
    result = score_readiness(
        checklist,
        dimensions=custom_dims,
        hard_gates=custom_gates,
        key_to_dimension=custom_mapping,
    )
    assert result.total_score == 50.0
    assert result.hard_gates_passed  # custom_a is CONFIRMED
    assert not result.is_ready  # total 50 < 95
