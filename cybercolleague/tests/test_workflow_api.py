"""Tests for workflow API endpoints."""

import pytest
from fastapi.testclient import TestClient

from cybercolleague.workflow.api import get_workflow_service
from cybercolleague.workflow.service import WorkflowService
from cybercolleague.ui.main import app


class TestWorkflowAPI:
    """Test workflow HTTP endpoints."""

    @pytest.fixture
    def client(self, tmp_path):
        """Create an API client backed by isolated workflow storage."""
        app.dependency_overrides[get_workflow_service] = (
            lambda: WorkflowService(base_dir=tmp_path)
        )
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.clear()

    def test_start_and_list_workflows(self, client):
        """Test starting and listing workflow sessions."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )

        assert created.status_code == 200
        data = created.json()
        assert data["session_id"]
        assert data["turn"]["kind"] == "needs_clarification"

        listed = client.get("/api/workflows")

        assert listed.status_code == 200
        workflows = listed.json()["workflows"]
        assert len(workflows) == 1
        assert workflows[0]["goal"] == "Continue the research project"
        assert workflows[0]["turn"] == "needs_clarification"
        assert workflows[0]["next_step"]
        assert workflows[0]["context_count"] >= 1
        assert workflows[0]["event_count"] >= 1
        assert workflows[0]["health_state"] == "blocked"
        assert workflows[0]["next_intent"] == "ask_user"
        assert workflows[0]["conversation_mode"] == "ask"

    def test_delete_workflow(self, client):
        """Test deleting a workflow through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Temporary workflow"},
        )
        session_id = created.json()["session_id"]

        deleted = client.delete(f"/api/workflows/{session_id}")
        status = client.get(f"/api/workflows/{session_id}/status")
        listed = client.get("/api/workflows")

        assert deleted.status_code == 200
        assert deleted.json() == {"session_id": session_id, "deleted": True}
        assert status.status_code == 404
        assert listed.json()["workflows"] == []

    def test_delete_missing_workflow_returns_404(self, client):
        """Test deleting an unknown workflow returns not found."""
        response = client.delete("/api/workflows/missing-session")

        assert response.status_code == 404
        assert response.json()["detail"] == "Workflow session not found"

    def test_get_workflow_snapshot(self, client):
        """Test fetching the full workflow snapshot."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        response = client.get(f"/api/workflows/{session_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["work"]["id"] == session_id
        assert data["work"]["goal"] == "Continue the research project"
        assert data["context"]["items"]
        assert data["events"]["events"]
        assert data["turn"]["kind"] == "needs_clarification"

    def test_update_workflow_goal(self, client):
        """Test updating a workflow goal through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        updated = client.patch(
            f"/api/workflows/{session_id}/goal",
            json={"goal": "Prepare the experiment reproduction script"},
        )
        snapshot = client.get(f"/api/workflows/{session_id}")

        assert updated.status_code == 200
        assert updated.json()["snapshot"]["work"]["goal"] == (
            "Prepare the experiment reproduction script"
        )
        assert snapshot.json()["work"]["goal"] == (
            "Prepare the experiment reproduction script"
        )

    def test_get_workflow_activity(self, client):
        """Test fetching recent workflow activity events."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        response = client.get(f"/api/workflows/{session_id}/activity?limit=2")

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert data["event_count"] >= 2
        assert len(data["events"]) == 2

    def test_get_workflow_next_action(self, client):
        """Test fetching the next assistant-facing action."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        response = client.get(f"/api/workflows/{session_id}/next")

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert data["can_act"] is False
        assert data["should_ask_user"] is True
        assert data["blocking_questions"]
        assert data["clarification_summary"]["has_blockers"] is True
        assert data["clarification_summary"]["next_question"]["id"]
        assert data["action_readiness"]["can_act"] is False
        assert data["workflow_health"]["state"] == "blocked"
        assert data["workflow_health"]["score"] < 50
        assert data["context_inventory"]["total"] >= 1
        assert data["progress_summary"]["checkpoint_count"] == 0
        assert data["workflow_guidance"]["primary_intent"] == "ask_user"
        assert data["workflow_guidance"]["priority"] == "critical"
        assert data["workflow_guidance"]["execution_risk"] == "user_input_required"
        assert data["workflow_guidance"]["display_message"]
        assert data["workflow_guidance"]["suggested_question"]
        assert data["workflow_guidance"]["conversation_prompt"]["mode"] == "ask"
        assert data["workflow_guidance"]["conversation_prompt"]["utterance"]
        assert data["workflow_guidance"]["action_plan"][0]["kind"] == "ask_user"
        assert data["action_readiness"]["readiness_score"] < 50
        assert data["next_action_summary"]["intent"] == "ask_user"
        assert data["next_action_summary"]["readiness_score"] < 50
        assert data["next_action_summary"]["first_step_kind"] == "ask_user"
        assert data["next_action_summary"]["conversation_mode"] == "ask"

    def test_get_workflow_handoff(self, client):
        """Test fetching a compact workflow handoff package."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        client.post(
            f"/api/workflows/{session_id}/context",
            json={"text": "The project plan is important.", "title": "Project Plan"},
        )

        response = client.get(
            f"/api/workflows/{session_id}/handoff?activity_limit=2&context_limit=2"
        )

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == session_id
        assert data["can_act"] is False
        assert data["blocking_questions"]
        assert data["clarification_summary"]["has_blockers"] is True
        assert data["action_readiness"]["recommended_focus"] == "ask_user"
        assert data["action_readiness"]["readiness_score"] < 50
        assert data["workflow_health"]["state"] == "blocked"
        assert data["context_inventory"]["total"] >= 2
        assert data["progress_summary"]["checkpoint_count"] == 0
        assert data["loop_progress"]["current_stage"] == "clarification"
        assert data["workflow_guidance"]["primary_intent"] == "ask_user"
        assert data["workflow_guidance"]["action_plan"]
        assert data["next_action_summary"]["intent"] == "ask_user"
        assert data["next_action_summary"]["first_step_kind"] == "ask_user"
        assert data["next_action_summary"]["conversation_mode"] == "ask"
        assert "operator_brief" in data
        assert "Intent: ask_user" in data["operator_brief"]
        assert "Health: blocked" in data["operator_brief"]
        assert data["activity_summary"]["event_count"] == 2
        assert data["pinned_context"]
        assert len(data["recent_activity"]) == 2
        assert "Goal: Continue the research project" in data["handoff_prompt"]
        assert "Context inventory:" in data["handoff_prompt"]
        assert "Progress summary:" in data["handoff_prompt"]
        assert "Workflow loop:" in data["handoff_prompt"]
        assert "Workflow guidance:" in data["handoff_prompt"]
        assert "Next action summary:" in data["handoff_prompt"]
        assert "Conversation mode: ask" in data["handoff_prompt"]
        assert "Workflow health:" in data["handoff_prompt"]

    def test_context_answers_and_status_flow(self, client):
        """Test adding context, answering questions, and checking status."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        context = client.post(
            f"/api/workflows/{session_id}/context",
            json={
                "text": "The Obsidian project plan is the source of truth.",
                "title": "Project plan",
            },
        )
        scope_answer = client.post(
            f"/api/workflows/{session_id}/answer",
            json={
                "question_id": "missing_project_scope",
                "answer": "workflow module",
            },
        )
        first_answer = client.post(
            f"/api/workflows/{session_id}/answer",
            json={
                "question_id": "missing_expected_output",
                "answer": "analysis, code, and a clear checkpoint",
            },
        )
        second_answer = client.post(
            f"/api/workflows/{session_id}/answer",
            json={
                "question_id": "missing_execution_boundary",
                "answer": "ask before large edits",
            },
        )
        status = client.get(f"/api/workflows/{session_id}/status")

        assert context.status_code == 200
        assert scope_answer.status_code == 200
        assert first_answer.status_code == 200
        assert second_answer.status_code == 200
        assert second_answer.json()["turn"]["kind"] == "ready_to_act"
        assert status.status_code == 200
        assert status.json()["context_count"] >= 2
        assert status.json()["clarification_summary"]["has_blockers"] is False
        assert status.json()["action_readiness"]["can_act"] is True
        assert status.json()["workflow_health"]["state"] == "ready"
        assert status.json()["progress_summary"]["needs_review"] is False

    def test_reference_open_and_checkpoint_endpoints(self, client):
        """Test resource-oriented workflow endpoints."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        reference = client.post(
            f"/api/workflows/{session_id}/reference",
            json={
                "source": "pdf",
                "text": "The opened paper explains the baseline method.",
                "title": "baseline.pdf",
                "path": "/tmp/baseline.pdf",
            },
        )
        opened = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "source": "obsidian",
                "title": "Research map",
                "path": "obsidian://research-map",
                "text": "User opened their project notes.",
                "pinned": True,
            },
        )
        checkpoint = client.post(
            f"/api/workflows/{session_id}/checkpoint",
            json={"text": "User confirmed the next implementation slice."},
        )

        assert reference.status_code == 200
        assert opened.status_code == 200
        assert checkpoint.status_code == 200
        assert checkpoint.json()["snapshot"]["events"]["events"]

    def test_reference_source_can_be_inferred(self, client):
        """Test API callers can omit source for common resources."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        document = client.post(
            f"/api/workflows/{session_id}/reference",
            json={
                "text": "The opened report contains project requirements.",
                "title": "requirements.docx",
                "path": "/work/requirements.docx",
            },
        )
        image = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "title": "result.png",
                "path": "/work/result.png",
                "text": "User opened an image of the latest result.",
            },
        )

        assert document.status_code == 200
        assert image.status_code == 200
        assert document.json()["snapshot"]["context"]["items"][-1]["source"] == "document"
        assert image.json()["snapshot"]["context"]["items"][-1]["source"] == "image"

    def test_open_resource_accepts_role(self, client):
        """Test API callers can mark what an opened resource means."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        response = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "title": "error.png",
                "path": "/work/error.png",
                "text": "User opened an error screenshot.",
                "role": "problem",
            },
        )

        assert response.status_code == 200
        item = response.json()["snapshot"]["context"]["items"][-1]
        assert item["source"] == "image"
        assert item["role"] == "problem"

    def test_tool_request_and_result_endpoints(self, client):
        """Test recording tool execution trace through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        requested = client.post(
            f"/api/workflows/{session_id}/tool-request",
            json={
                "tool_name": "shell_exec",
                "summary": "Run workflow tests",
                "reason": "Verify the workflow change.",
                "input_preview": "pytest",
                "correlation_id": "tool-1",
            },
        )
        result = client.post(
            f"/api/workflows/{session_id}/tool-result",
            json={
                "tool_name": "shell_exec",
                "summary": "Tests passed",
                "success": True,
                "output_preview": "33 passed",
                "correlation_id": "tool-1",
            },
        )
        activity = client.get(f"/api/workflows/{session_id}/activity?limit=10")

        assert requested.status_code == 200
        assert result.status_code == 200
        event_types = [
            event["event_type"]
            for event in activity.json()["events"]
        ]
        assert "tool_requested" in event_types
        assert "tool_result_recorded" in event_types

    def test_verification_and_delivery_endpoints(self, client):
        """Test recording verification and delivery through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        client.post(
            f"/api/workflows/{session_id}/context",
            json={"text": "The workflow module matters most."},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_project_scope", "answer": "workflow module"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={
                "question_id": "missing_core_context",
                "answer": "The workflow module matters most.",
            },
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_expected_output", "answer": "analysis and code"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_execution_boundary", "answer": "ask before edits"},
        )

        verified = client.post(
            f"/api/workflows/{session_id}/verification",
            json={
                "summary": "Tests passed locally.",
                "success": True,
                "evidence": "33 passed",
            },
        )
        delivered = client.post(
            f"/api/workflows/{session_id}/delivery",
            json={
                "summary": "Delivered verified progress.",
                "result_preview": "Tests passed locally.",
            },
        )
        next_action = client.get(f"/api/workflows/{session_id}/next")

        assert verified.status_code == 200
        assert delivered.status_code == 200
        assert delivered.json()["snapshot"]["work"]["status"] == "DELIVERED"
        assert next_action.json()["progress_summary"]["delivered"] is True
        assert next_action.json()["action_readiness"]["recommended_focus"] == "done"
        assert next_action.json()["workflow_guidance"]["primary_intent"] == "complete"

    def test_review_endpoint(self, client):
        """Test recording a user review decision through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        client.post(
            f"/api/workflows/{session_id}/context",
            json={"text": "The workflow module matters most."},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_project_scope", "answer": "workflow module"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_expected_output", "answer": "analysis and code"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_execution_boundary", "answer": "ask before edits"},
        )

        review = client.post(
            f"/api/workflows/{session_id}/review",
            json={
                "summary": "User requested a clearer final summary.",
                "decision": "changes_requested",
                "next_step": "Rewrite final summary",
            },
        )
        next_action = client.get(f"/api/workflows/{session_id}/next")

        assert review.status_code == 200
        assert review.json()["snapshot"]["work"]["status"] == "READY_TO_ACT"
        assert "Rewrite final summary" in review.json()["snapshot"]["work"]["pending_steps"]
        assert next_action.json()["progress_summary"]["latest_review_decision"] == (
            "changes_requested"
        )
        assert next_action.json()["loop_progress"]["current_stage"] == "execution"
        assert next_action.json()["workflow_guidance"]["primary_intent"] == "execute_step"
        assert next_action.json()["workflow_guidance"]["requires_confirmation"] is True
        assert next_action.json()["workflow_guidance"]["priority"] == "normal"
        assert next_action.json()["workflow_guidance"]["display_message"] == (
            "可以进入下一步执行。"
        )
        assert next_action.json()["workflow_guidance"]["action_plan"][0]["kind"] == (
            "request_confirmation"
        )

    def test_context_pin_endpoint(self, client):
        """Test pinning and unpinning workflow context."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        context = client.post(
            f"/api/workflows/{session_id}/context",
            json={"text": "Temporary context", "pinned": False},
        )
        item_id = context.json()["snapshot"]["context"]["items"][-1]["id"]

        pinned = client.patch(
            f"/api/workflows/{session_id}/context/{item_id}/pin",
            json={"pinned": True},
        )
        unpinned = client.patch(
            f"/api/workflows/{session_id}/context/{item_id}/pin",
            json={"pinned": False},
        )

        assert pinned.status_code == 200
        assert pinned.json()["snapshot"]["context"]["items"][-1]["pinned"] is True
        assert unpinned.status_code == 200
        assert unpinned.json()["snapshot"]["context"]["items"][-1]["pinned"] is False

    def test_context_update_endpoint(self, client):
        """Test reclassifying workflow context through the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        opened = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "title": "paper.pdf",
                "path": "/work/paper.pdf",
                "text": "User opened this paper.",
            },
        )
        item_id = opened.json()["snapshot"]["context"]["items"][-1]["id"]

        updated = client.patch(
            f"/api/workflows/{session_id}/context/{item_id}",
            json={
                "role": "current_state",
                "importance": "high",
                "pinned": True,
                "note": "Methods section is the key evidence.",
            },
        )

        item = updated.json()["snapshot"]["context"]["items"][-1]
        assert updated.status_code == 200
        assert item["role"] == "current_state"
        assert item["importance"] == "high"
        assert item["pinned"] is True
        assert "Methods section is the key evidence." in item["content"]

    def test_context_update_note_resolves_resource_followup(self, client):
        """Test context update notes stop repeated sparse-resource questions."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        client.post(
            f"/api/workflows/{session_id}/context",
            json={"text": "The workflow module matters most."},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_project_scope", "answer": "workflow module"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_expected_output", "answer": "analysis and code"},
        )
        client.post(
            f"/api/workflows/{session_id}/answer",
            json={"question_id": "missing_execution_boundary", "answer": "ask before edits"},
        )
        opened = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "title": "result.png",
                "path": "/work/result.png",
                "text": "Look.",
                "role": "background",
            },
        )
        item_id = opened.json()["snapshot"]["context"]["items"][-1]["id"]
        before_update = client.get(f"/api/workflows/{session_id}/next").json()

        assert before_update["workflow_guidance"]["primary_intent"] == (
            "ask_resource_detail"
        )
        assert before_update["workflow_guidance"]["action_plan"][1]["kind"] == (
            "update_context_item"
        )
        assert "resource_detail_missing" in before_update["action_readiness"]["warnings"]
        assert before_update["workflow_health"]["state"] == "needs_context"
        assert before_update["workflow_guidance"]["action_plan"][1]["target_id"] == (
            item_id
        )

        client.patch(
            f"/api/workflows/{session_id}/context/{item_id}",
            json={"note": "This image is the current result chart."},
        )
        next_action = client.get(f"/api/workflows/{session_id}/next").json()

        assert next_action["context_inventory"]["resources"][-1]["has_user_note"] is True
        assert next_action["context_inventory"]["resource_followups"] == []
        assert "resource_detail_missing" not in next_action["action_readiness"]["warnings"]
        assert next_action["workflow_guidance"]["primary_intent"] != "ask_resource_detail"

    def test_empty_context_update_returns_422(self, client):
        """Test empty context updates are rejected by the API."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]
        opened = client.post(
            f"/api/workflows/{session_id}/open",
            json={
                "title": "paper.pdf",
                "path": "/work/paper.pdf",
                "text": "User opened this paper.",
            },
        )
        item_id = opened.json()["snapshot"]["context"]["items"][-1]["id"]

        response = client.patch(
            f"/api/workflows/{session_id}/context/{item_id}",
            json={},
        )

        assert response.status_code == 422
        assert "At least one context update" in response.json()["detail"]

    def test_invalid_enum_returns_422(self, client):
        """Test invalid enum values return a client error."""
        created = client.post(
            "/api/workflows",
            json={"goal": "Continue the research project"},
        )
        session_id = created.json()["session_id"]

        response = client.post(
            f"/api/workflows/{session_id}/open",
            json={"source": "not_a_source", "text": "bad source"},
        )

        assert response.status_code == 422
        assert "Invalid source" in response.json()["detail"]

    def test_missing_workflow_returns_404(self, client):
        """Test unknown workflow sessions return a not-found response."""
        response = client.get("/api/workflows/missing-session/status")

        assert response.status_code == 404
        assert response.json()["detail"] == "Workflow session not found"

    def test_invalid_session_id_returns_422(self, client):
        """Test unsafe session ids return a client error."""
        response = client.get("/api/workflows/!!!/status")

        assert response.status_code == 422
        assert "session_id" in response.json()["detail"]
