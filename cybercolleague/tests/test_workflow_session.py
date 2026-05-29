"""Tests for the high-level workflow session bridge."""

from cybercolleague.context import (
    ContextEventStatus,
    ContextEventLog,
    ContextEventType,
    ContextImportance,
    ContextRole,
    ContextSource,
    WorkspaceContext,
)
from cybercolleague.workflow import StepKind, TaskStatus, WorkflowSession, WorkSession


class TestWorkflowSession:
    """Test binding task state and workspace context."""

    def test_default_context_uses_work_session_id(self):
        """Test a default workflow session creates matching workspace context."""
        session = WorkflowSession()

        assert session.context.session_id == session.work.id
        assert session.events.session_id == session.work.id

    def test_add_user_goal_sets_goal_and_pins_context(self):
        """Test user goals update both work state and context."""
        session = WorkflowSession()

        item = session.add_user_goal("Continue the research project")

        assert session.work.goal == "Continue the research project"
        assert item.role == ContextRole.GOAL
        assert item.importance == ContextImportance.CRITICAL
        assert item.pinned is True
        assert session.context.get_pinned_items() == [item]
        assert session.events.events[-1].event_type == ContextEventType.GOAL_UPDATED
        assert session.events.events[-1].context_item_ids == [item.id]

    def test_add_user_context_records_important_note(self):
        """Test user explanations are stored as important context."""
        session = WorkflowSession()

        item = session.add_user_context(
            "这个 Obsidian 页面是项目总纲。",
            title="Project Plan",
        )

        assert item.source == ContextSource.USER_SPEECH
        assert item.role == ContextRole.IMPORTANT_NOTE
        assert item.title == "Project Plan"
        assert item.pinned is True
        assert session.events.events[-1].event_type == ContextEventType.USER_MARKED_IMPORTANT

    def test_add_reference_records_external_material(self):
        """Test adding a PDF, code file, dataset, or webpage reference."""
        session = WorkflowSession()

        item = session.add_reference(
            source=ContextSource.PDF,
            title="paper.pdf",
            uri_or_path="/research/paper.pdf",
            content="User says the methods section is most relevant.",
            importance=ContextImportance.HIGH,
        )

        assert item.source == ContextSource.PDF
        assert item.role == ContextRole.REFERENCE
        assert item.uri_or_path == "/research/paper.pdf"
        assert session.context.get_by_source(ContextSource.PDF) == [item]
        assert session.events.events[-1].event_type == ContextEventType.REFERENCE_ADDED
        assert session.events.events[-1].resource_uri == "/research/paper.pdf"

    def test_reference_role_answer_updates_latest_reference(self):
        """Test answering a reference-role question updates the resource role."""
        session = WorkflowSession()
        item = session.add_reference(
            source=ContextSource.DOCUMENT,
            title="progress.docx",
            uri_or_path="/work/progress.docx",
            content="User opened a progress document.",
        )

        answer_item = session.answer_question(
            "reference_role_unclear",
            "This is the current progress report.",
        )

        assert item.role == ContextRole.CURRENT_STATE
        assert item.metadata["role_explanation"] == "This is the current progress report."
        assert answer_item is not None
        assert answer_item.title == "Reference role"

    def test_build_initial_plan_uses_work_state(self):
        """Test planning runs against the bound work session."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        session.add_user_context("The workflow module matters most.")
        session.work.add_fact("project_scope", "workflow module")
        session.work.add_fact("expected_output", "code")
        session.work.add_fact("execution_boundary", "ask before edits")

        plan = session.build_initial_plan()

        assert session.work.status == TaskStatus.READY_TO_ACT
        assert plan.next_step is not None
        assert plan.next_step.kind == StepKind.OBSERVE
        assert session.events.events[-1].event_type == ContextEventType.PLAN_BUILT

    def test_build_initial_plan_blocks_on_required_questions(self):
        """Test planning asks required questions before tool execution."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        session.work.add_fact("project_scope", "workflow module")
        session.add_user_context("The workflow module matters most.")

        plan = session.build_initial_plan()

        assert session.work.status == TaskStatus.NEEDS_CLARIFICATION
        assert [step.kind for step in plan.steps] == [StepKind.ASK_USER, StepKind.ASK_USER]
        assert "你希望我最终交付什么形式的结果？" in plan.steps[0].title
        assert "我可以直接改代码和运行命令" in plan.steps[1].title
        assert session.events.events[-1].payload["blocked_by"] == [
            "missing_expected_output",
            "missing_execution_boundary",
        ]

    def test_answer_question_updates_known_facts_and_context(self):
        """Test user answers are applied to work state and context."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        plan = session.build_initial_plan()

        answered_question = next(
            step.title for step in plan.steps
            if "最终交付" in step.title
        )
        item = session.answer_question("missing_expected_output", "代码和简短说明")

        assert session.work.known_facts["expected_output"] == "代码和简短说明"
        assert item.title == "Expected output"
        assert item.pinned is True
        assert answered_question not in session.work.open_questions
        assert session.events.events[-1].event_type == ContextEventType.USER_MARKED_IMPORTANT

    def test_answer_question_marks_asked_event_applied(self):
        """Test answering a question marks the related asked event applied."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        session.build_initial_plan()

        session.answer_question("missing_expected_output", "代码和简短说明")
        asked_events = session.events.get_by_correlation("missing_expected_output")
        assistant_event = next(
            event for event in asked_events
            if event.event_type == ContextEventType.ASSISTANT_ASKED
        )

        assert assistant_event.status == ContextEventStatus.APPLIED

    def test_answering_required_questions_allows_action_plan(self):
        """Test planning proceeds after required answers are known."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        session.answer_question("missing_project_scope", "workflow module")
        session.answer_question("missing_core_context", "The workflow module matters most.")
        session.answer_question("missing_expected_output", "code")
        session.answer_question("missing_execution_boundary", "ask before edits")

        plan = session.build_initial_plan()

        assert session.work.status == TaskStatus.READY_TO_ACT
        assert plan.next_step is not None
        assert plan.next_step.kind == StepKind.OBSERVE

    def test_build_agent_context_includes_goal_context_and_questions(self):
        """Test agent context includes task state, workspace context, and questions."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("这个数据表第三列最重要。", title="Dataset note")
        session.work.add_question("Which module should I inspect first?")

        context = session.build_agent_context()

        assert "Goal: Continue the research project" in context
        assert "Status:" in context
        assert "Pinned context:" in context
        assert "Recent workspace events:" in context
        assert "这个数据表第三列最重要。" in context
        assert "Open questions:" in context
        assert "Which module should I inspect first?" in context

    def test_custom_work_and_context_can_be_supplied(self):
        """Test callers can pass prebuilt work and context objects."""
        work = WorkSession(goal="Review project notes")
        context = WorkspaceContext(session_id=work.id)
        events = ContextEventLog(session_id=work.id)

        session = WorkflowSession(work=work, context=context, events=events)

        assert session.work is work
        assert session.context is context
        assert session.events is events
