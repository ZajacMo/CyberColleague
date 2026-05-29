"""Tests for the centralized workflow engine."""

from cybercolleague.context import ContextSource
from cybercolleague.workflow import (
    StepKind,
    WorkflowEngine,
    WorkflowSession,
    WorkflowTurnKind,
)


class TestWorkflowEngine:
    """Test turn-level workflow coordination."""

    def test_advance_without_goal_requests_goal(self):
        """Test empty sessions ask for a goal before anything else."""
        engine = WorkflowEngine()

        turn = engine.advance()

        assert turn.kind == WorkflowTurnKind.NEEDS_GOAL
        assert [question.id for question in turn.questions] == ["missing_goal"]
        assert turn.plan.next_step is not None
        assert turn.plan.next_step.kind == StepKind.ASK_USER

    def test_advance_with_goal_blocks_on_required_clarification(self):
        """Test required output and execution answers block action planning."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("The workflow module matters most.")
        engine = WorkflowEngine(session=session)

        turn = engine.advance()
        question_ids = {question.id for question in turn.questions}

        assert turn.kind == WorkflowTurnKind.NEEDS_CLARIFICATION
        assert question_ids == {
            "missing_project_scope",
            "missing_expected_output",
            "missing_execution_boundary",
        }
        assert all(step.kind == StepKind.ASK_USER for step in turn.plan.steps)

    def test_answering_questions_allows_ready_to_act(self):
        """Test the engine advances to action once required facts are known."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("The workflow module matters most.")
        engine = WorkflowEngine(session=session)

        engine.answer_question("missing_project_scope", "workflow module")
        engine.answer_question("missing_expected_output", "code and analysis")
        engine.answer_question("missing_execution_boundary", "ask before edits")
        turn = engine.advance()

        assert turn.kind == WorkflowTurnKind.READY_TO_ACT
        assert turn.plan.next_step is not None
        assert turn.plan.next_step.kind == StepKind.OBSERVE
        assert "Goal: Continue the research project" in turn.agent_context

    def test_missing_context_blocks_action(self):
        """Test strict context questions block action."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.work.add_fact("project_scope", "workflow module")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")
        engine = WorkflowEngine(session=session)

        turn = engine.advance()
        question_ids = {question.id for question in turn.questions}

        assert turn.kind == WorkflowTurnKind.NEEDS_CLARIFICATION
        assert "missing_core_context" in question_ids
        assert turn.plan.next_step is not None
        assert turn.plan.next_step.kind == StepKind.ASK_USER

    def test_reference_role_question_is_coordinated_by_engine(self):
        """Test unexplained references block action when strict."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_reference(
            source=ContextSource.PDF,
            title="paper.pdf",
            content="A paper the user opened.",
        )
        session.work.add_fact("project_scope", "workflow module")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")
        engine = WorkflowEngine(session=session)

        turn = engine.advance()
        question_ids = {question.id for question in turn.questions}

        assert turn.kind == WorkflowTurnKind.NEEDS_CLARIFICATION
        assert "reference_role_unclear" in question_ids
