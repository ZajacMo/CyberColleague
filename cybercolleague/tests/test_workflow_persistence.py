"""Tests for workflow snapshot persistence."""

from cybercolleague.workflow import (
    WorkflowEngine,
    WorkflowSession,
    build_workflow_snapshot,
)
from cybercolleague.workflow.persistence import (
    delete_workflow_snapshot,
    get_snapshot_path,
    list_workflow_snapshots,
    load_workflow_session,
    load_workflow_snapshot_data,
    save_workflow_snapshot,
)


class TestWorkflowPersistence:
    """Test saving and loading workflow snapshot data."""

    def test_save_and_load_workflow_snapshot(self, tmp_path):
        """Test a workflow snapshot round-trips through JSON storage."""
        session = WorkflowSession()
        session.add_user_goal("Continue research")
        session.add_user_context("The workflow module matters most.")
        session.answer_question("missing_project_scope", "workflow module")
        session.answer_question("missing_expected_output", "analysis")
        session.answer_question("missing_execution_boundary", "ask before edits")
        turn = WorkflowEngine(session).advance()

        path = save_workflow_snapshot(
            build_workflow_snapshot(session, turn),
            base_dir=tmp_path,
        )
        data = load_workflow_snapshot_data(session.work.id, base_dir=tmp_path)

        assert path.exists()
        assert data["work"]["goal"] == "Continue research"
        assert data["turn"]["kind"] == "ready_to_act"

    def test_list_workflow_snapshots(self, tmp_path):
        """Test listing saved snapshots returns lightweight metadata."""
        first = WorkflowSession()
        first.add_user_goal("First goal")
        second = WorkflowSession()
        second.add_user_goal("Second goal")

        save_workflow_snapshot(build_workflow_snapshot(first), base_dir=tmp_path)
        save_workflow_snapshot(build_workflow_snapshot(second), base_dir=tmp_path)

        snapshots = list_workflow_snapshots(base_dir=tmp_path)
        goals = {snapshot["goal"] for snapshot in snapshots}

        assert goals == {"First goal", "Second goal"}
        assert all(snapshot["path"] for snapshot in snapshots)

    def test_delete_workflow_snapshot(self, tmp_path):
        """Test deleting a persisted snapshot."""
        session = WorkflowSession()
        session.add_user_goal("Delete me")
        save_workflow_snapshot(build_workflow_snapshot(session), base_dir=tmp_path)

        deleted = delete_workflow_snapshot(session.work.id, base_dir=tmp_path)
        deleted_again = delete_workflow_snapshot(session.work.id, base_dir=tmp_path)

        assert deleted is True
        assert deleted_again is False

    def test_snapshot_path_sanitizes_session_id(self, tmp_path):
        """Test unsafe characters are stripped from snapshot filenames."""
        path = get_snapshot_path("../abc def", base_dir=tmp_path)

        assert path.name == "abcdef.json"
        assert path.parent.name == "workflows"

    def test_load_workflow_session_restores_session(self, tmp_path):
        """Test persisted snapshots can be restored into WorkflowSession."""
        session = WorkflowSession()
        session.add_user_goal("Restore me")
        session.add_user_context("The workflow module matters most.")
        session.answer_question("missing_project_scope", "workflow module")
        session.answer_question("missing_expected_output", "analysis")
        session.answer_question("missing_execution_boundary", "ask before edits")
        turn = WorkflowEngine(session).advance()
        save_workflow_snapshot(build_workflow_snapshot(session, turn), base_dir=tmp_path)

        restored = load_workflow_session(session.work.id, base_dir=tmp_path)
        restored_turn = WorkflowEngine(restored).advance()

        assert restored.work.goal == "Restore me"
        assert restored.work.known_facts["execution_boundary"] == "ask before edits"
        assert restored_turn.kind.value == "ready_to_act"
