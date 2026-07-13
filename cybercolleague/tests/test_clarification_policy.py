"""Tests for session-level clarification policy."""

from cybercolleague.context import ContextEventType, ContextImportance, ContextRole, ContextSource
from cybercolleague.workflow import (
    WorkflowSession,
    generate_session_questions,
    get_active_session_questions,
    get_pending_session_questions,
    get_required_session_questions,
    record_session_question_asked,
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
        questions_by_id = {question.id: question for question in questions}

        assert "reference_role_unclear" in questions_by_id
        assert "paper.pdf" in questions_by_id["reference_role_unclear"].question
        assert "核心依据" in questions_by_id["reference_role_unclear"].question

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

    def test_typed_resource_role_does_not_ask_reference_role(self):
        """Test resources with a specific role do not need role clarification."""
        session = WorkflowSession()
        session.add_user_goal("Continue my research project")
        session.record_opened_resource(
            source=ContextSource.DOCUMENT,
            title="progress.docx",
            description="User opened the latest progress report.",
            role=ContextRole.CURRENT_STATE,
        )
        session.work.add_fact("project_scope", "research materials")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        questions = generate_session_questions(session, record_events=False)
        question_ids = {question.id for question in questions}

        assert "reference_role_unclear" not in question_ids

    def test_missing_expected_output_and_execution_boundary_are_optional(self):
        """Test deliverable and execution permissions are optional so agent can act first."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        required_ids = {
            question.id for question in get_required_session_questions(session)
        }
        active_ids = {
            question.id
            for question in get_active_session_questions(session, record_events=False)
        }

        assert "missing_expected_output" not in required_ids
        assert "missing_execution_boundary" not in required_ids
        assert "missing_expected_output" in active_ids
        assert "missing_execution_boundary" in active_ids

    def test_answered_required_question_is_no_longer_a_blocker(self):
        """Test a surfaced and answered vague-goal question does not repeat."""
        session = WorkflowSession()
        session.add_user_goal("继续")
        record_session_question_asked(session, "vague_goal")
        session.answer_question("vague_goal", "请完成代码实现并运行测试")

        required_ids = {
            question.id for question in get_required_session_questions(session)
        }

        assert "vague_goal" not in required_ids

    def test_work_material_reference_skips_project_scope_question(self):
        """Test sharing a code/pdf/dataset reference lets agent infer scope without asking."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_reference(
            source=ContextSource.CODE,
            title="workflow/engine.py",
            content="Workflow engine source file.",
        )

        active_ids = {
            question.id
            for question in get_active_session_questions(session, record_events=False)
        }

        assert "missing_project_scope" not in active_ids

    def test_generating_questions_does_not_record_assistant_asked_events(self):
        """Test candidate questions are not treated as surfaced questions."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        questions = generate_session_questions(session)
        asked_events = session.events.get_by_type(ContextEventType.ASSISTANT_ASKED)

        assert questions
        assert asked_events == []

    def test_records_assistant_asked_when_question_is_surfaced(self):
        """Test surfaced questions are explicitly recorded in the event log."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        question = record_session_question_asked(session, "missing_expected_output")
        asked_events = session.events.get_by_type(ContextEventType.ASSISTANT_ASKED)

        assert question is not None
        assert [event.correlation_id for event in asked_events] == [
            "missing_expected_output"
        ]

    def test_does_not_repeat_previously_asked_questions(self):
        """Test new-question generation does not repeat the same correlation id."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.add_user_context("The workflow module matters most.")

        first = generate_session_questions(session, record_events=True)
        second = generate_session_questions(session)

        assert first
        assert second == []

    def test_optional_questions_are_active_but_not_pending_until_surfaced(self):
        """Test optional questions only become pending after they are surfaced."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        first = get_active_session_questions(session)
        second = get_active_session_questions(session)
        pending = get_pending_session_questions(session)

        assert [question.id for question in first] == [
            "missing_project_scope",
            "missing_core_context",
        ]
        assert [question.id for question in second] == [
            "missing_project_scope",
            "missing_core_context",
        ]
        assert pending == []

        record_session_question_asked(session, "missing_project_scope")

        assert [
            question.id for question in get_pending_session_questions(session)
        ] == ["missing_project_scope"]

    def test_answered_questions_are_not_pending(self):
        """Test answered questions leave the pending question set."""
        session = WorkflowSession()
        session.add_user_goal("Improve this project")
        session.work.add_fact("expected_output", "analysis")
        session.work.add_fact("execution_boundary", "ask before edits")

        record_session_question_asked(session, "missing_project_scope")
        session.answer_question("missing_project_scope", "workflow module")

        pending_ids = {question.id for question in get_pending_session_questions(session)}

        assert "missing_project_scope" not in pending_ids
