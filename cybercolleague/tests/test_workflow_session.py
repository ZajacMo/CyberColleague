"""Tests for the high-level workflow session bridge."""

from cybercolleague.context import (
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

    def test_build_initial_plan_uses_work_state(self):
        """Test planning runs against the bound work session."""
        session = WorkflowSession()
        session.add_user_goal("Add a context bridge")
        session.work.add_fact("project_scope", "workflow module")

        plan = session.build_initial_plan()

        assert session.work.status == TaskStatus.READY_TO_ACT
        assert plan.next_step is not None
        assert plan.next_step.kind == StepKind.OBSERVE
        assert session.events.events[-1].event_type == ContextEventType.PLAN_BUILT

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
