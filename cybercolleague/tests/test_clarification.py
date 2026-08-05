"""Tests for workflow clarification rules."""

from cybercolleague.workflow.clarification import (
    AnswerType,
    generate_clarifying_questions,
)
from cybercolleague.workflow.state import WorkSession


class TestClarification:
    """Test active question generation."""

    def test_missing_goal_generates_required_question(self):
        """Test empty sessions ask for the user's goal."""
        session = WorkSession()

        questions = generate_clarifying_questions(session)

        assert len(questions) == 1
        assert questions[0].id == "missing_goal"
        assert questions[0].required is True

    def test_vague_goal_generates_output_question(self):
        """Test vague goals trigger clarification."""
        session = WorkSession(goal="帮我")

        questions = generate_clarifying_questions(session)
        question_ids = {question.id for question in questions}

        assert "vague_goal" in question_ids

    def test_missing_scope_is_optional(self):
        """Test project scope is suggested but not required, so agent can start work."""
        session = WorkSession(goal="Add workflow state primitives")

        questions = generate_clarifying_questions(session)
        scope_question = next(
            question for question in questions
            if question.id == "missing_project_scope"
        )

        assert scope_question.required is False
        assert scope_question.answer_type == AnswerType.CHOICE

    def test_known_scope_avoids_scope_question(self):
        """Test known project scope prevents repeated scope questions."""
        session = WorkSession(goal="Add workflow state primitives")
        session.add_fact("project_scope", "workflow module")

        questions = generate_clarifying_questions(session)
        question_ids = {question.id for question in questions}

        assert "missing_project_scope" not in question_ids
