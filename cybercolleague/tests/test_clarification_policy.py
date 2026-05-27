"""Tests for session-level clarification policy."""

from cybercolleague.context import ContextEventType, ContextImportance, ContextRole, ContextSource
from cybercolleague.workflow import (
    WorkflowSession,
    generate_session_questions,
    get_required_session_questions,
)


class TestClarificationPolicy:
    """Test context-aware active question generation."""

    def test_missing_goal_uses_base_question_only(self):
        """Test empty sessions still ask for the task goal first."""
        session = WorkflowSession()

        questions = generate_session_questions(session, record_events=False)

        assert [question.id for question in questions] == ["missing_goal"]

    def test_goal_without_core_context_asks_for_priority_material(self):
        """Test a goal alone is not enough for desktop collaboration."""
        session = WorkflowSession()
        session.add_user_goal("Continue my research project")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        questions = generate_session_questions(session, record_events=False)
        question_ids = {question.id for question in questions}

        assert "missing_core_context" in question_ids

    def test_pinned_context_satisfies_core_context(self):
        """Test user-highlighted context prevents asking for core material."""
        session = WorkflowSession()
        session.add_user_goal("Continue my research project")
        session.add_user_context("这个 Obsidian 页面是项目总纲。")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        questions = generate_session_questions(session, record_events=False)
        question_ids = {question.id for question in questions}

        assert "missing_core_context" not in question_ids

    def test_reference_without_explanation_asks_for_reference_role(self):
        """Test references need user explanation when no context explains them."""
        session = WorkflowSession()
        session.add_user_goal("Continue my research project")
        session.add_reference(
            source=ContextSource.PDF,
            title="paper.pdf",
            content="A paper the user opened.",
        )
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        questions = generate_session_questions(session, record_events=False)
        question_ids = {question.id for question in questions}

        assert "reference_role_unclear" in question_ids

    def test_reference_with_user_explanation_does_not_ask_reference_role(self):
        """Test explanatory user context clarifies reference purpose."""
        session = WorkflowSession()
        session.add_user_goal("Continue my research project")
        session.add_reference(
            source=ContextSource.PDF,
            title="paper.pdf",
            content="A paper the user opened.",
        )
        session.add_user_context(
            "这篇论文的方法部分最重要。",
            role=ContextRole.IMPORTANT_NOTE,
            importance=ContextImportance.HIGH,
        )
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        questions = generate_session_questions(session, record_events=False)
        question_ids = {question.id for question in questions}

        assert "reference_role_unclear" not in question_ids

    def test_missing_expected_output_and_execution_boundary_are_required(self):
        """Test deliverable and execution permissions are required questions."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        questions = get_required_session_questions(session)
        required_ids = {question.id for question in questions if question.required}

        assert "missing_expected_output" in required_ids
        assert "missing_execution_boundary" in required_ids

    def test_records_assistant_asked_events(self):
        """Test generated questions are recorded in the event log."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        questions = generate_session_questions(session)
        asked_events = session.events.get_by_type(ContextEventType.ASSISTANT_ASKED)
        asked_ids = {event.correlation_id for event in asked_events}

        assert questions
        assert {question.id for question in questions}.issubset(asked_ids)

    def test_does_not_repeat_previously_asked_questions(self):
        """Test policy does not ask the same correlation id twice."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        first = generate_session_questions(session)
        second = generate_session_questions(session)

        assert first
        assert second == []
