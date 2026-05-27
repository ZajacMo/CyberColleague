"""Tests for workflow planning primitives."""

from cybercolleague.workflow.planning import (
    PlanStep,
    StepKind,
    build_initial_plan,
)
from cybercolleague.workflow.state import TaskStatus, WorkSession


class TestTaskPlanning:
    """Test initial planning behavior."""

    def test_plan_step_completion(self):
        """Test marking an individual plan step complete."""
        step = PlanStep(
            title="Ask user for goal",
            kind=StepKind.ASK_USER,
        )

        step.complete()

        assert step.done is True

    def test_next_step_returns_first_incomplete_step(self):
        """Test task plans expose the next incomplete step."""
        session = WorkSession(goal="Add workflow planning")
        session.add_fact("project_scope", "workflow module")
        plan = build_initial_plan(session)

        first_step = plan.next_step
        assert first_step is not None

        first_step.complete()

        assert plan.next_step is not None
        assert plan.next_step.id != first_step.id

    def test_missing_goal_creates_ask_user_plan(self):
        """Test missing goals produce a clarification-first plan."""
        session = WorkSession()

        plan = build_initial_plan(session)

        assert session.status == TaskStatus.NEEDS_CLARIFICATION
        assert len(plan.steps) == 1
        assert plan.steps[0].kind == StepKind.ASK_USER
        assert session.open_questions == ["你希望我完成什么具体目标？"]

    def test_clear_goal_creates_action_loop_plan(self):
        """Test clear goals produce the minimal execution loop."""
        session = WorkSession(goal="Add workflow planning primitives")
        session.add_fact("project_scope", "workflow module")

        plan = build_initial_plan(session)
        step_kinds = [step.kind for step in plan.steps]

        assert session.status == TaskStatus.READY_TO_ACT
        assert step_kinds == [
            StepKind.OBSERVE,
            StepKind.PLAN,
            StepKind.USE_TOOL,
            StepKind.VERIFY,
            StepKind.DELIVER,
        ]

    def test_optional_scope_question_does_not_block_plan(self):
        """Test optional scope questions do not prevent initial planning."""
        session = WorkSession(goal="Add workflow planning primitives")

        plan = build_initial_plan(session)

        assert session.status == TaskStatus.READY_TO_ACT
        assert plan.next_step is not None
        assert plan.next_step.kind == StepKind.OBSERVE
