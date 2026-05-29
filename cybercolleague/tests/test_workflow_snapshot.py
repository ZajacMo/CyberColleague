"""Tests for workflow snapshot serialization."""

import json

from cybercolleague.context import ContextSource
from cybercolleague.workflow import (
    WorkflowEngine,
    WorkflowSession,
    WorkflowTurnKind,
    build_workflow_snapshot,
    restore_workflow_session,
)


class TestWorkflowSnapshot:
    """Test exporting workflow state to JSON-friendly data."""

    def test_snapshot_includes_session_context_events_and_turn(self):
        """Test a snapshot captures all major workflow sections."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("The workflow module matters most.")
        session.add_reference(
            source=ContextSource.PDF,
            title="paper.pdf",
            content="The user opened a relevant paper.",
        )
        engine = WorkflowEngine(session=session)
        turn = engine.advance()

        snapshot = build_workflow_snapshot(session, turn)
        data = snapshot.to_dict()

        assert data["work"]["goal"] == "Continue the research project"
        assert len(data["context"]["items"]) == 3
        assert len(data["events"]["events"]) >= 4
        assert data["turn"]["kind"] == WorkflowTurnKind.NEEDS_CLARIFICATION.value
        assert "agent_context" in data

    def test_snapshot_is_json_serializable(self):
        """Test snapshot output can be encoded as JSON."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("The workflow module matters most.")
        session.answer_question("missing_project_scope", "workflow module")
        session.answer_question("missing_expected_output", "analysis")
        session.answer_question("missing_execution_boundary", "ask before edits")
        turn = WorkflowEngine(session=session).advance()

        data = build_workflow_snapshot(session, turn).to_dict()
        encoded = json.dumps(data, ensure_ascii=False)

        assert "Continue the research project" in encoded
        assert "ready_to_act" in encoded

    def test_turn_serialization_includes_questions_and_plan(self):
        """Test workflow turn serialization is complete enough for UI use."""
        session = WorkflowSession()
        engine = WorkflowEngine(session=session)

        turn = engine.advance()
        data = turn.to_dict()

        assert data["kind"] == WorkflowTurnKind.NEEDS_GOAL.value
        assert data["questions"][0]["id"] == "missing_goal"
        assert data["plan"]["next_step"]["kind"] == "ask_user"
        assert data["next_step_title"]

    def test_snapshot_without_turn(self):
        """Test snapshots can be exported before a turn is produced."""
        session = WorkflowSession()
        session.add_user_goal("Draft a plan")

        data = build_workflow_snapshot(session).to_dict()

        assert data["turn"] is None
        assert data["work"]["goal"] == "Draft a plan"

    def test_restore_workflow_session_from_snapshot_data(self):
        """Test restoring a workflow session from snapshot data."""
        session = WorkflowSession()
        session.add_user_goal("Continue the research project")
        session.add_user_context("The workflow module matters most.")
        session.answer_question("missing_project_scope", "workflow module")
        session.answer_question("missing_expected_output", "analysis")
        session.answer_question("missing_execution_boundary", "ask before edits")
        turn = WorkflowEngine(session=session).advance()
        data = build_workflow_snapshot(session, turn).to_dict()

        restored = restore_workflow_session(data)
        restored_event_count = len(restored.events.events)
        restored_turn = WorkflowEngine(restored).advance()

        assert restored.work.id == session.work.id
        assert restored.work.goal == "Continue the research project"
        assert restored.work.known_facts["expected_output"] == "analysis"
        assert len(restored.context.items) == len(session.context.items)
        assert restored_event_count == len(session.events.events)
        assert len(restored.events.events) >= restored_event_count
        assert restored_turn.kind == WorkflowTurnKind.READY_TO_ACT
