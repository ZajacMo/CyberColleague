"""Tests for workflow session state."""

from cybercolleague.workflow.state import TaskStatus, WorkSession


class TestWorkSession:
    """Test long-running workflow session primitives."""

    def test_initial_state(self):
        """Test new sessions start with empty goal and NEW status."""
        session = WorkSession()

        assert session.id is not None
        assert session.goal == ""
        assert session.status == TaskStatus.NEW
        assert session.known_facts == {}
        assert session.open_questions == []

    def test_set_goal_updates_goal(self):
        """Test setting a task goal."""
        session = WorkSession()

        session.set_goal("  Build a workflow loop  ")

        assert session.goal == "Build a workflow loop"

    def test_transition(self):
        """Test status transition."""
        session = WorkSession()

        session.transition(TaskStatus.UNDERSTANDING)

        assert session.status == TaskStatus.UNDERSTANDING

    def test_add_and_resolve_question(self):
        """Test tracking unresolved user questions."""
        session = WorkSession()

        session.add_question("Which module should I work on?")
        session.add_question("Which module should I work on?")

        assert session.open_questions == ["Which module should I work on?"]

        session.resolve_question("Which module should I work on?")

        assert session.open_questions == []

    def test_complete_step(self):
        """Test moving a pending step to completed steps."""
        session = WorkSession()

        session.add_pending_step("Inspect workflow package")
        session.complete_step("Inspect workflow package")

        assert session.pending_steps == []
        assert session.completed_steps == ["Inspect workflow package"]
