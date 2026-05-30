"""Tests for workflow service operations."""

import pytest

from cybercolleague.context import ContextImportance, ContextRole, ContextSource
from cybercolleague.workflow import WorkflowService, WorkflowTurnKind


def _make_ready_workflow(service: WorkflowService, goal: str = "Continue research"):
    started = service.start_workflow(goal)
    service.answer_question(started.session.work.id, "missing_project_scope", "workflow module")
    service.answer_question(
        started.session.work.id,
        "missing_core_context",
        "The workflow module matters most.",
    )
    service.answer_question(started.session.work.id, "missing_expected_output", "analysis and code")
    return service.answer_question(
        started.session.work.id,
        "missing_execution_boundary",
        "ask before edits",
    )


class TestWorkflowService:
    """Test high-level workflow service behavior."""

    def test_start_workflow_persists_snapshot(self, tmp_path):
        """Test starting a workflow advances and saves it."""
        service = WorkflowService(base_dir=tmp_path)

        result = service.start_workflow("Continue research")

        assert result.session.work.goal == "Continue research"
        assert result.saved_path.exists()
        assert result.turn.kind == WorkflowTurnKind.NEEDS_CLARIFICATION
        assert result.snapshot_data["work"]["id"] == result.session.work.id

    def test_add_context_updates_persisted_workflow(self, tmp_path):
        """Test adding user context reloads, updates, advances, and saves."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.add_context(
            started.session.work.id,
            "The Obsidian project plan is critical.",
            title="Project Plan",
        )

        assert updated.session.context.get_pinned_items()
        assert "The Obsidian project plan is critical." in updated.snapshot_data["agent_context"]

    def test_update_goal_persists_new_goal(self, tmp_path):
        """Test updating a workflow goal records and persists the new goal."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.update_goal(
            started.session.work.id,
            "Prepare the experiment reproduction script",
        )
        snapshot = service.get_snapshot(started.session.work.id)

        assert updated.session.work.goal == "Prepare the experiment reproduction script"
        assert snapshot["work"]["goal"] == "Prepare the experiment reproduction script"
        assert snapshot["context"]["items"][-1]["role"] == "goal"

    def test_answer_question_moves_workflow_toward_ready(self, tmp_path):
        """Test answering required questions changes the workflow turn."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        service.answer_question(
            started.session.work.id,
            "missing_project_scope",
            "workflow module",
        )
        service.answer_question(
            started.session.work.id,
            "missing_core_context",
            "The workflow module matters most.",
        )
        after_output = service.answer_question(
            started.session.work.id,
            "missing_expected_output",
            "analysis and code",
        )
        after_boundary = service.answer_question(
            started.session.work.id,
            "missing_execution_boundary",
            "ask before edits",
        )

        assert after_output.session.work.known_facts["expected_output"] == "analysis and code"
        assert after_boundary.turn.kind == WorkflowTurnKind.READY_TO_ACT

    def test_add_reference_persists_material(self, tmp_path):
        """Test adding an external reference through the service."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.add_reference(
            started.session.work.id,
            source=ContextSource.PDF,
            title="paper.pdf",
            uri_or_path="/tmp/paper.pdf",
            content="The user opened this paper.",
            importance=ContextImportance.HIGH,
        )

        references = updated.session.context.get_by_source(ContextSource.PDF)

        assert len(references) == 1
        assert references[0].title == "paper.pdf"

    def test_set_context_pin_persists_pin_state(self, tmp_path):
        """Test service can pin and unpin context items."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        updated = service.add_context(
            started.session.work.id,
            "A note that starts unpinned.",
            pinned=False,
        )
        item_id = updated.session.context.items[-1].id

        pinned = service.set_context_pin(
            started.session.work.id,
            item_id,
            pinned=True,
        )
        unpinned = service.set_context_pin(
            started.session.work.id,
            item_id,
            pinned=False,
        )

        assert pinned.session.context.items[-1].pinned is True
        assert unpinned.session.context.items[-1].pinned is False

    def test_update_context_item_persists_workflow_usage(self, tmp_path):
        """Test context items can be reclassified after user explanation."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        opened = service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="User opened this paper.",
        )
        item_id = opened.session.context.items[-1].id

        updated = service.update_context_item(
            ready.session.work.id,
            item_id,
            role=ContextRole.CURRENT_STATE,
            importance=ContextImportance.HIGH,
            pinned=True,
            note="Methods section is the key evidence.",
        )
        next_action = service.get_next_action(ready.session.work.id)

        item = updated.session.context.items[-1]
        assert item.role == ContextRole.CURRENT_STATE
        assert item.importance == ContextImportance.HIGH
        assert item.pinned is True
        assert "Methods section is the key evidence." in item.content
        assert item_id not in next_action["context_inventory"]["unresolved_reference_ids"]
        update_events = [
            event for event in updated.session.events.events
            if event.event_type.value == "user_marked_important"
        ]
        assert update_events
        assert any(
            event.event_type.value == "user_marked_important"
            for event in updated.session.events.events
        )
        assert update_events[-1].payload["note"] == (
            "Methods section is the key evidence."
        )

    def test_update_context_item_requires_a_change(self, tmp_path):
        """Test empty context updates are rejected."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        opened = service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="User opened this paper.",
        )
        item_id = opened.session.context.items[-1].id

        with pytest.raises(ValueError, match="At least one context update"):
            service.update_context_item(ready.session.work.id, item_id)

    def test_open_resource_records_resource_event(self, tmp_path):
        """Test recording a user-opened resource."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.open_resource(
            started.session.work.id,
            source=ContextSource.OBSIDIAN,
            title="Project Plan",
            uri_or_path="obsidian://project-plan",
            description="User says this is the project outline.",
            pinned=True,
        )

        resource_events = [
            event for event in updated.session.events.events
            if event.event_type.value == "user_opened_resource"
        ]

        assert resource_events
        assert resource_events[-1].resource_uri == "obsidian://project-plan"
        assert updated.session.context.get_by_source(ContextSource.OBSIDIAN)

    def test_open_resource_infers_source_from_path(self, tmp_path):
        """Test opened files can infer their source type from the path."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        document = service.open_resource(
            started.session.work.id,
            title="Research Brief",
            uri_or_path="/work/research-brief.docx",
            description="User opened a Word document with task notes.",
            pinned=True,
        )
        image = service.open_resource(
            started.session.work.id,
            title="Result Plot",
            uri_or_path="/work/result-plot.png",
            description="User opened a chart image.",
        )

        assert document.session.context.get_by_source(ContextSource.DOCUMENT)
        assert image.session.context.get_by_source(ContextSource.IMAGE)

    def test_open_resource_records_specific_role(self, tmp_path):
        """Test opened resources can carry a direct workflow role."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.open_resource(
            started.session.work.id,
            title="error.png",
            uri_or_path="/work/error.png",
            description="User opened a screenshot of the error.",
            role=ContextRole.PROBLEM,
        )

        item = updated.session.context.items[-1]

        assert item.source == ContextSource.IMAGE
        assert item.role == ContextRole.PROBLEM

    def test_loop_progress_tracks_observed_resource_sources(self, tmp_path):
        """Test workflow loop progress summarizes observed work materials."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/tmp/paper.pdf",
            description="The paper is the main reference.",
            pinned=True,
        )
        service.open_resource(
            ready.session.work.id,
            title="notes.docx",
            uri_or_path="/tmp/notes.docx",
            description="The notes describe the expected writeup.",
        )

        next_action = service.get_next_action(ready.session.work.id)

        assert next_action["loop_progress"]["resource_count"] == 2
        assert next_action["loop_progress"]["resource_sources"] == ["document", "pdf"]
        assert "observation" not in next_action["loop_progress"]["missing_stages"]

    def test_context_inventory_groups_common_material_sources(self, tmp_path):
        """Test context inventory tracks broad office material categories."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="The paper is the main reference.",
        )
        service.open_resource(
            ready.session.work.id,
            title="result.png",
            uri_or_path="/work/result.png",
            description="The image shows the current result.",
        )
        service.open_resource(
            ready.session.work.id,
            title="dataset.csv",
            uri_or_path="/work/dataset.csv",
            description="The dataset supports the analysis.",
        )
        service.open_resource(
            ready.session.work.id,
            title="method page",
            uri_or_path="https://example.com/method",
            description="The webpage explains the method.",
        )

        handoff = service.get_handoff(ready.session.work.id)
        inventory = handoff["context_inventory"]

        assert inventory["source_groups"]["documents"] == 1
        assert inventory["source_groups"]["visual"] == 1
        assert inventory["source_groups"]["code_data"] == 1
        assert inventory["source_groups"]["web"] == 1
        assert inventory["missing_common_source_groups"] == []
        assert inventory["resources"][-1]["capture_hint"]
        assert "Observed source groups: code_data, documents, visual, web" in (
            handoff["handoff_prompt"]
        )

    def test_guidance_asks_for_sparse_resource_detail(self, tmp_path):
        """Test sparse opened materials trigger a source-specific follow-up."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="See this.",
            role=ContextRole.BACKGROUND,
        )

        next_action = service.get_next_action(ready.session.work.id)
        handoff = service.get_handoff(ready.session.work.id)

        assert next_action["should_ask_user"] is True
        assert next_action["workflow_guidance"]["primary_intent"] == (
            "ask_resource_detail"
        )
        assert next_action["workflow_guidance"]["suggested_target"]["title"] == (
            "paper.pdf"
        )
        assert "paper.pdf" in next_action["workflow_guidance"]["suggested_question"]
        assert next_action["workflow_guidance"]["conversation_prompt"]["mode"] == "ask"
        assert next_action["workflow_guidance"]["conversation_prompt"]["save_as"] == (
            "resource_context"
        )
        assert "resource_detail_missing" in next_action["action_readiness"]["warnings"]
        assert next_action["workflow_health"]["state"] == "needs_context"
        assert "resource_detail_missing" in next_action["workflow_health"]["reasons"]
        assert next_action["workflow_guidance"]["action_plan"][1]["kind"] == (
            "update_context_item"
        )
        assert next_action["workflow_guidance"]["action_plan"][1]["target_id"] == (
            next_action["workflow_guidance"]["suggested_target"]["id"]
        )
        assert next_action["next_action_summary"]["requires_user_input"] is True
        assert next_action["next_action_summary"]["conversation_mode"] == "ask"
        assert handoff["context_inventory"]["resource_followups"][-1]["title"] == (
            "paper.pdf"
        )
        assert "Resource followups:" in handoff["handoff_prompt"]

    def test_context_update_resolves_sparse_resource_followup(self, tmp_path):
        """Test user notes prevent repeated sparse-resource questions."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        opened = service.open_resource(
            ready.session.work.id,
            title="result.png",
            uri_or_path="/work/result.png",
            description="Look.",
            role=ContextRole.BACKGROUND,
        )
        item_id = opened.session.context.items[-1].id

        service.update_context_item(
            ready.session.work.id,
            item_id,
            note="This image is the current result chart.",
        )
        next_action = service.get_next_action(ready.session.work.id)

        resources = next_action["context_inventory"]["resources"]
        assert resources[-1]["has_user_note"] is True
        assert next_action["context_inventory"]["resource_followups"] == []
        assert "resource_detail_missing" not in next_action["action_readiness"]["warnings"]
        assert next_action["workflow_guidance"]["primary_intent"] != (
            "ask_resource_detail"
        )

    def test_handoff_summarizes_latest_context_update(self, tmp_path):
        """Test handoff activity summary highlights recent context updates."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        opened = service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="User opened this paper.",
        )
        item_id = opened.session.context.items[-1].id

        service.update_context_item(
            ready.session.work.id,
            item_id,
            role=ContextRole.CURRENT_STATE,
            note="Methods section is the key evidence.",
        )
        handoff = service.get_handoff(ready.session.work.id)

        assert handoff["activity_summary"]["latest_context_update"] == (
            "Updated context item: paper.pdf"
        )
        assert "Latest context update: Updated context item: paper.pdf" in (
            handoff["handoff_prompt"]
        )

    def test_list_workflows(self, tmp_path):
        """Test service can list persisted workflows."""
        service = WorkflowService(base_dir=tmp_path)
        service.start_workflow("First")
        service.start_workflow("Second")

        workflows = service.list_workflows()
        goals = {workflow["goal"] for workflow in workflows}

        assert goals == {"First", "Second"}

    def test_list_workflows_includes_summary_fields(self, tmp_path):
        """Test workflow listings include fields useful for UI summaries."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("First")
        service.add_context(started.session.work.id, "Important project note.")

        workflow = service.list_workflows()[0]

        assert workflow["turn"] == "needs_clarification"
        assert workflow["next_step"]
        assert workflow["context_count"] >= 2
        assert workflow["event_count"] >= 1
        assert workflow["updated_at"]
        assert workflow["health_state"] == "blocked"
        assert workflow["health_score"] < 50
        assert workflow["next_intent"] == "ask_user"
        assert workflow["conversation_mode"] == "ask"
        assert workflow["should_ask_user"] is True

    def test_delete_workflow_removes_snapshot(self, tmp_path):
        """Test service can delete a persisted workflow."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Disposable workflow")

        deleted = service.delete_workflow(started.session.work.id)
        missing = service.delete_workflow(started.session.work.id)

        assert deleted is True
        assert missing is False
        assert service.list_workflows() == []

    def test_record_checkpoint_persists_progress(self, tmp_path):
        """Test service records a workflow checkpoint."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.record_checkpoint(
            started.session.work.id,
            "User confirmed the current plan is correct.",
        )
        checkpoint_events = [
            event for event in updated.session.events.events
            if event.event_type.value == "checkpoint_recorded"
        ]

        assert checkpoint_events
        assert "current plan" in checkpoint_events[-1].summary
        assert updated.session.context.get_pinned_items()

    def test_record_tool_request_and_result(self, tmp_path):
        """Test service records tool requests and results."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        requested = service.record_tool_request(
            started.session.work.id,
            "shell_exec",
            summary="Run tests",
            reason="Verify workflow changes.",
            input_preview="pytest",
            correlation_id="tool-1",
        )
        succeeded = service.record_tool_result(
            started.session.work.id,
            "shell_exec",
            summary="Tests passed",
            success=True,
            output_preview="33 passed",
            correlation_id="tool-1",
        )

        request_events = [
            event for event in requested.session.events.events
            if event.event_type.value == "tool_requested"
        ]
        result_events = [
            event for event in succeeded.session.events.events
            if event.event_type.value == "tool_result_recorded"
        ]

        assert request_events[-1].payload["tool_name"] == "shell_exec"
        assert request_events[-1].correlation_id == "tool-1"
        assert result_events[-1].payload["success"] is True
        assert result_events[-1].payload["output_preview"] == "33 passed"

    def test_execution_lifecycle_preserves_acting_and_verifying_status(self, tmp_path):
        """Test tool execution moves ready workflows through acting and verifying."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)

        requested = service.record_tool_request(
            ready.session.work.id,
            "shell_exec",
            summary="Run tests",
            correlation_id="tool-1",
        )
        succeeded = service.record_tool_result(
            ready.session.work.id,
            "shell_exec",
            summary="Tests passed",
            success=True,
            output_preview="33 passed",
            correlation_id="tool-1",
        )

        assert requested.session.work.status.name == "ACTING"
        assert requested.session.work.pending_steps == ["Run tests"]
        assert succeeded.session.work.status.name == "VERIFYING"
        assert "Run tests" in succeeded.session.work.completed_steps
        assert succeeded.session.work.pending_steps == []

    def test_record_failed_tool_result_marks_error(self, tmp_path):
        """Test failed tool results are marked as errors."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        updated = service.record_tool_result(
            started.session.work.id,
            "shell_exec",
            summary="Tests failed",
            success=False,
            output_preview="1 failed",
        )
        result_events = [
            event for event in updated.session.events.events
            if event.event_type.value == "tool_result_recorded"
        ]

        assert result_events[-1].status.value == "error"
        assert result_events[-1].payload["success"] is False

    def test_failed_tool_result_moves_ready_workflow_to_review(self, tmp_path):
        """Test failed tool results move ready workflows to review."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)

        failed = service.record_tool_result(
            ready.session.work.id,
            "shell_exec",
            summary="Tests failed",
            success=False,
            output_preview="1 failed",
        )
        next_action = service.get_next_action(ready.session.work.id)

        assert failed.session.work.status.name == "NEEDS_REVIEW"
        assert next_action["can_act"] is False
        assert next_action["action_readiness"]["recommended_focus"] == "review_with_user"

    def test_get_status_returns_compact_view(self, tmp_path):
        """Test service exposes a compact workflow status."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.add_context(started.session.work.id, "Project plan matters.")

        status = service.get_status(started.session.work.id)

        assert status["session_id"] == started.session.work.id
        assert status["goal"] == "Continue research"
        assert status["context_count"] >= 2
        assert status["active_questions"]
        assert status["clarification_summary"]["has_blockers"] is True
        assert status["clarification_summary"]["next_question"]["id"]
        assert status["context_inventory"]["total"] >= 2
        assert status["context_inventory"]["role_counts"]["goal"] == 1
        assert status["progress_summary"]["checkpoint_count"] == 0
        assert status["progress_summary"]["tool_request_count"] == 0
        assert status["loop_progress"]["current_stage"] == "clarification"
        assert status["loop_progress"]["pinned_context_count"] >= 1
        assert status["action_readiness"]["recommended_focus"] == "ask_user"
        assert status["workflow_health"]["state"] == "blocked"
        assert status["workflow_guidance"]["primary_intent"] == "ask_user"
        assert status["event_count"] >= 1

    def test_get_status_includes_progress_summary(self, tmp_path):
        """Test status summarizes checkpoints and tool outcomes."""
        service = WorkflowService(base_dir=tmp_path)
        started = _make_ready_workflow(service)
        service.record_tool_request(
            started.session.work.id,
            "shell_exec",
            summary="Run tests",
            correlation_id="tool-1",
        )
        service.record_tool_result(
            started.session.work.id,
            "shell_exec",
            summary="Tests failed",
            success=False,
            output_preview="1 failed",
            correlation_id="tool-1",
        )
        service.record_checkpoint(
            started.session.work.id,
            "Investigated the failing test.",
            completed_step="Run tests",
        )

        status = service.get_status(started.session.work.id)

        assert status["progress_summary"]["checkpoint_count"] == 1
        assert status["progress_summary"]["latest_checkpoint"]["summary"] == (
            "Investigated the failing test."
        )
        assert status["progress_summary"]["tool_request_count"] == 1
        assert status["progress_summary"]["failed_tool_count"] == 1
        assert status["progress_summary"]["needs_review"] is True
        assert status["loop_progress"]["current_stage"] == "review"
        assert "review" in status["loop_progress"]["attention_stages"]
        assert "Run tests" in status["progress_summary"]["completed_steps"]

    def test_verification_and_delivery_close_execution_loop(self, tmp_path):
        """Test verification and delivery create a durable execution loop."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.record_tool_request(
            ready.session.work.id,
            "shell_exec",
            summary="Run tests",
            correlation_id="tool-1",
        )
        service.record_tool_result(
            ready.session.work.id,
            "shell_exec",
            summary="Tests passed",
            success=True,
            output_preview="33 passed",
            correlation_id="tool-1",
        )
        verified = service.record_verification(
            ready.session.work.id,
            "Tests passed locally.",
            success=True,
            evidence="33 passed",
        )
        delivered = service.record_delivery(
            ready.session.work.id,
            "Delivered verified progress to the user.",
            result_preview="Tests passed locally.",
        )
        status = service.get_status(ready.session.work.id)
        next_action = service.get_next_action(ready.session.work.id)

        assert verified.session.work.status.name == "READY_TO_ACT"
        assert delivered.session.work.status.name == "DELIVERED"
        assert status["progress_summary"]["verification_count"] == 1
        assert status["progress_summary"]["delivered"] is True
        assert status["workflow_guidance"]["primary_intent"] == "complete"
        assert status["workflow_guidance"]["should_ask_user"] is False
        assert next_action["can_act"] is False
        assert next_action["action_readiness"]["recommended_focus"] == "done"
        assert next_action["loop_progress"]["current_stage"] == "delivery"
        assert next_action["loop_progress"]["next_stage"] == ""
        assert next_action["workflow_guidance"]["primary_intent"] == "complete"
        assert next_action["workflow_guidance"]["should_ask_user"] is False

    def test_failed_verification_moves_workflow_to_review(self, tmp_path):
        """Test failed verification requests review instead of continuing."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)

        failed = service.record_verification(
            ready.session.work.id,
            "Output did not match the requested result.",
            success=False,
            evidence="Mismatch in generated report.",
        )
        next_action = service.get_next_action(ready.session.work.id)

        assert failed.session.work.status.name == "NEEDS_REVIEW"
        assert next_action["progress_summary"]["failed_verification_count"] == 1
        assert next_action["progress_summary"]["needs_review"] is True
        assert next_action["action_readiness"]["recommended_focus"] == "review_with_user"
        assert next_action["loop_progress"]["current_stage"] == "review"

    def test_review_approval_resolves_needs_review(self, tmp_path):
        """Test user approval returns a reviewed workflow to ready."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.record_verification(
            ready.session.work.id,
            "Output needs review.",
            success=False,
            evidence="Mismatch",
        )

        reviewed = service.record_review(
            ready.session.work.id,
            "User accepted the result after explanation.",
            decision="approved",
        )
        next_action = service.get_next_action(ready.session.work.id)

        assert reviewed.session.work.status.name == "READY_TO_ACT"
        assert next_action["progress_summary"]["review_count"] == 1
        assert next_action["progress_summary"]["latest_review_decision"] == "approved"
        assert next_action["progress_summary"]["needs_review"] is False
        assert next_action["can_act"] is True

    def test_review_changes_requested_adds_pending_step(self, tmp_path):
        """Test user change requests reopen action with a concrete pending step."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.record_verification(
            ready.session.work.id,
            "Output needs review.",
            success=False,
        )

        reviewed = service.record_review(
            ready.session.work.id,
            "User wants a clearer summary.",
            decision="changes_requested",
            next_step="Rewrite delivery summary",
        )

        assert reviewed.session.work.status.name == "READY_TO_ACT"
        assert "Rewrite delivery summary" in reviewed.session.work.pending_steps

    def test_review_blocked_waits_for_user(self, tmp_path):
        """Test blocked review moves workflow to waiting-for-user."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)

        reviewed = service.record_review(
            ready.session.work.id,
            "User needs to provide missing credentials.",
            decision="blocked",
            next_step="Provide credentials",
        )
        next_action = service.get_next_action(ready.session.work.id)

        assert reviewed.session.work.status.name == "WAITING_FOR_USER"
        assert "Provide credentials" in reviewed.session.work.open_questions
        assert next_action["action_readiness"]["recommended_focus"] == "wait_for_user"

    def test_review_rejected_remains_in_review(self, tmp_path):
        """Test rejected review keeps workflow in review."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)

        reviewed = service.record_review(
            ready.session.work.id,
            "User rejected the result.",
            decision="rejected",
        )
        next_action = service.get_next_action(ready.session.work.id)

        assert reviewed.session.work.status.name == "NEEDS_REVIEW"
        assert next_action["can_act"] is False
        assert next_action["action_readiness"]["recommended_focus"] == "review_with_user"

    def test_get_snapshot_returns_full_persisted_view(self, tmp_path):
        """Test service exposes the full persisted workflow snapshot."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        snapshot = service.get_snapshot(started.session.work.id)

        assert snapshot["work"]["id"] == started.session.work.id
        assert snapshot["work"]["goal"] == "Continue research"
        assert snapshot["context"]["items"]
        assert snapshot["events"]["events"]
        assert snapshot["turn"]["kind"] == "needs_clarification"

    def test_get_activity_returns_recent_events(self, tmp_path):
        """Test service exposes recent workflow events."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        activity = service.get_activity(started.session.work.id, limit=2)

        assert activity["session_id"] == started.session.work.id
        assert activity["event_count"] >= 2
        assert len(activity["events"]) == 2
        assert "event_type" in activity["events"][-1]

    def test_get_next_action_blocks_on_required_questions(self, tmp_path):
        """Test next action explains when the workflow needs user input."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        next_action = service.get_next_action(started.session.work.id)

        assert next_action["can_act"] is False
        assert next_action["should_ask_user"] is True
        assert next_action["blocking_questions"]
        assert next_action["clarification_summary"]["has_blockers"] is True
        assert next_action["clarification_summary"]["required_count"] >= 1
        assert next_action["action_readiness"]["can_act"] is False
        assert next_action["action_readiness"]["readiness_score"] < 50
        assert next_action["workflow_health"]["state"] == "blocked"
        assert next_action["workflow_health"]["score"] < 50
        assert "clarification_required" in next_action["action_readiness"]["blockers"]
        assert next_action["context_inventory"]["total"] >= 1
        assert next_action["next_step"]["kind"] == "ask_user"
        assert next_action["workflow_guidance"]["primary_intent"] == "ask_user"
        assert next_action["workflow_guidance"]["should_ask_user"] is True
        assert next_action["workflow_guidance"]["suggested_question"]

    def test_get_next_action_allows_ready_workflows(self, tmp_path):
        """Test next action shows when the assistant can act."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.answer_question(
            started.session.work.id,
            "missing_project_scope",
            "workflow module",
        )
        service.answer_question(
            started.session.work.id,
            "missing_core_context",
            "The workflow module matters most.",
        )
        service.answer_question(
            started.session.work.id,
            "missing_expected_output",
            "analysis and code",
        )
        service.answer_question(
            started.session.work.id,
            "missing_execution_boundary",
            "ask before edits",
        )

        next_action = service.get_next_action(started.session.work.id)

        assert next_action["can_act"] is True
        assert next_action["should_ask_user"] is False
        assert next_action["blocking_questions"] == []
        assert next_action["clarification_summary"]["has_blockers"] is False
        assert next_action["action_readiness"]["can_act"] is True
        assert next_action["action_readiness"]["readiness_score"] == 90
        assert next_action["action_readiness"]["recommended_focus"] == "execute_next_step"
        assert next_action["progress_summary"]["needs_review"] is False
        assert next_action["next_step"]["kind"] == "observe"
        assert next_action["workflow_guidance"]["primary_intent"] == "execute_step"
        assert next_action["workflow_guidance"]["should_ask_user"] is False
        assert next_action["workflow_guidance"]["execution_boundary"] == "ask before edits"
        assert next_action["workflow_guidance"]["requires_confirmation"] is True
        assert next_action["workflow_guidance"]["execution_risk"] == (
            "confirmation_required"
        )
        assert next_action["workflow_guidance"]["action_plan"][0]["kind"] == (
            "request_confirmation"
        )
        assert next_action["workflow_guidance"]["conversation_prompt"]["mode"] == (
            "confirm"
        )
        assert next_action["next_action_summary"]["intent"] == "execute_step"
        assert next_action["next_action_summary"]["readiness_score"] == 90
        assert next_action["next_action_summary"]["first_step_kind"] == (
            "request_confirmation"
        )
        assert next_action["next_action_summary"]["conversation_mode"] == "confirm"
        assert next_action["workflow_health"]["state"] == "ready"
        assert next_action["workflow_health"]["score"] >= 80

    def test_get_next_action_warns_after_failed_tool_result(self, tmp_path):
        """Test failed tool results remain visible to the next action view."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.answer_question(
            started.session.work.id,
            "missing_project_scope",
            "workflow module",
        )
        service.answer_question(
            started.session.work.id,
            "missing_core_context",
            "The workflow module matters most.",
        )
        service.answer_question(
            started.session.work.id,
            "missing_expected_output",
            "analysis and code",
        )
        service.answer_question(
            started.session.work.id,
            "missing_execution_boundary",
            "ask before edits",
        )
        service.record_tool_result(
            started.session.work.id,
            "shell_exec",
            summary="Tests failed",
            success=False,
            output_preview="1 failed",
        )

        next_action = service.get_next_action(started.session.work.id)

        assert next_action["can_act"] is False
        assert next_action["progress_summary"]["failed_tool_count"] == 1
        assert next_action["progress_summary"]["needs_review"] is True
        assert "failed_tool_results" in next_action["action_readiness"]["warnings"]
        assert next_action["action_readiness"]["recommended_focus"] == "review_with_user"
        assert next_action["workflow_guidance"]["primary_intent"] == "review_with_user"
        assert "needs_review" in next_action["workflow_guidance"]["rationale_codes"]

    def test_get_next_action_warns_on_unresolved_reference_roles(self, tmp_path):
        """Test ready workflows can still warn about generic references."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.answer_question(
            started.session.work.id,
            "missing_project_scope",
            "workflow module",
        )
        service.answer_question(
            started.session.work.id,
            "missing_core_context",
            "The workflow module matters most.",
        )
        service.add_reference(
            started.session.work.id,
            title="brief.docx",
            uri_or_path="/work/brief.docx",
            content="User opened a project brief.",
        )
        service.answer_question(
            started.session.work.id,
            "reference_role_unclear",
            "This is background material.",
        )
        unresolved = service.add_reference(
            started.session.work.id,
            title="extra.pdf",
            uri_or_path="/work/extra.pdf",
            content="User opened an extra PDF.",
        )
        service.answer_question(
            started.session.work.id,
            "missing_expected_output",
            "analysis and code",
        )
        service.answer_question(
            started.session.work.id,
            "missing_execution_boundary",
            "ask before edits",
        )

        next_action = service.get_next_action(started.session.work.id)

        assert next_action["can_act"] is True
        assert "unresolved_reference_roles" in next_action["action_readiness"]["warnings"]
        assert unresolved.session.context.items[-1].id in (
            next_action["context_inventory"]["unresolved_reference_ids"]
        )
        assert next_action["context_inventory"]["unresolved_resources"][-1]["title"] == (
            "extra.pdf"
        )
        assert next_action["workflow_guidance"]["primary_intent"] == "clarify_reference"
        assert next_action["workflow_guidance"]["priority"] == "high"
        assert next_action["workflow_guidance"]["execution_risk"] == (
            "user_input_required"
        )
        assert next_action["workflow_guidance"]["should_ask_user"] is True
        assert next_action["workflow_guidance"]["suggested_target"]["source"] == "pdf"
        assert next_action["workflow_guidance"]["suggested_target"]["title"] == "extra.pdf"
        assert "extra.pdf" in next_action["workflow_guidance"]["suggested_question"]
        assert next_action["workflow_guidance"]["display_message"] == (
            "先确认 extra.pdf 在任务里的作用。"
        )
        assert next_action["workflow_guidance"]["decision_options"][0]["id"] == (
            "core_evidence"
        )
        assert next_action["workflow_guidance"]["action_plan"][0]["kind"] == "ask_user"
        assert next_action["workflow_guidance"]["action_plan"][1]["kind"] == (
            "update_context_item"
        )
        assert next_action["workflow_guidance"]["action_plan"][1]["target_id"] == (
            unresolved.session.context.items[-1].id
        )

    def test_guidance_asks_source_specific_resource_questions(self, tmp_path):
        """Test guidance adapts unresolved-resource questions by source type."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.open_resource(
            ready.session.work.id,
            title="result.png",
            uri_or_path="/work/result.png",
            description="User opened the latest result image.",
            pinned=True,
        )

        next_action = service.get_next_action(ready.session.work.id)
        guidance = next_action["workflow_guidance"]

        assert guidance["primary_intent"] == "clarify_reference"
        assert guidance["suggested_target"]["source"] == "image"
        assert "result.png" in guidance["suggested_question"]
        assert "结果图" in guidance["suggested_question"]
        assert guidance["decision_options"][0]["id"] == "result_chart"
        assert "Extract visible labels" in guidance["inspection_hints"][1]

    def test_guidance_recommends_verification_after_successful_tool(self, tmp_path):
        """Test guidance asks to verify successful actions before delivery."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.record_tool_request(
            ready.session.work.id,
            "shell_exec",
            summary="Run tests",
            correlation_id="tool-1",
        )
        service.record_tool_result(
            ready.session.work.id,
            "shell_exec",
            summary="Tests passed",
            success=True,
            output_preview="33 passed",
            correlation_id="tool-1",
        )

        next_action = service.get_next_action(ready.session.work.id)

        assert next_action["workflow_guidance"]["primary_intent"] == "verify_result"
        assert next_action["workflow_guidance"]["execution_risk"] == "low"
        assert next_action["workflow_guidance"]["action_plan"][0]["kind"] == "verify"
        assert "verification_required" in (
            next_action["workflow_guidance"]["rationale_codes"]
        )

    def test_guidance_recommends_delivery_after_verification(self, tmp_path):
        """Test guidance asks to deliver after a successful verification."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.record_verification(
            ready.session.work.id,
            "Tests passed locally.",
            success=True,
            evidence="33 passed",
        )

        next_action = service.get_next_action(ready.session.work.id)

        assert next_action["workflow_guidance"]["primary_intent"] == "deliver_result"
        assert next_action["workflow_guidance"]["action_plan"][0]["kind"] == "summarize"
        assert "verified_not_delivered" in (
            next_action["workflow_guidance"]["rationale_codes"]
        )

    def test_get_handoff_packages_next_action_and_context(self, tmp_path):
        """Test handoff packages the state an agent needs next."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.add_context(
            started.session.work.id,
            "The Obsidian plan is the source of truth.",
            title="Project Plan",
        )

        handoff = service.get_handoff(started.session.work.id, activity_limit=2)

        assert handoff["session_id"] == started.session.work.id
        assert handoff["can_act"] is False
        assert handoff["blocking_questions"]
        assert handoff["clarification_summary"]["has_blockers"] is True
        assert handoff["action_readiness"]["recommended_focus"] == "ask_user"
        assert handoff["action_readiness"]["readiness_score"] < 50
        assert handoff["workflow_guidance"]["primary_intent"] == "ask_user"
        assert handoff["workflow_guidance"]["priority"] == "critical"
        assert "Intent: ask_user" in handoff["operator_brief"]
        assert "Health: blocked" in handoff["operator_brief"]
        assert handoff["context_inventory"]["total"] >= 2
        assert handoff["progress_summary"]["checkpoint_count"] == 0
        assert handoff["loop_progress"]["current_stage"] == "clarification"
        assert handoff["pinned_context"]
        assert len(handoff["recent_activity"]) == 2
        assert handoff["activity_summary"]["event_count"] == 2
        assert "Goal: Continue research" in handoff["handoff_prompt"]
        assert "Operator brief:" in handoff["handoff_prompt"]
        assert "Context inventory:" in handoff["handoff_prompt"]
        assert "Progress summary:" in handoff["handoff_prompt"]
        assert "Workflow loop:" in handoff["handoff_prompt"]
        assert "Workflow guidance:" in handoff["handoff_prompt"]
        assert "Priority: critical" in handoff["handoff_prompt"]
        assert "Execution risk: user_input_required" in handoff["handoff_prompt"]
        assert "Readiness score:" in handoff["handoff_prompt"]
        assert "Activity summary:" in handoff["handoff_prompt"]

    def test_get_handoff_allows_ready_workflows(self, tmp_path):
        """Test handoff reflects when a workflow is ready for action."""
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")
        service.answer_question(
            started.session.work.id,
            "missing_project_scope",
            "workflow module",
        )
        service.answer_question(
            started.session.work.id,
            "missing_core_context",
            "The workflow module matters most.",
        )
        service.answer_question(
            started.session.work.id,
            "missing_expected_output",
            "analysis and code",
        )
        service.answer_question(
            started.session.work.id,
            "missing_execution_boundary",
            "ask before edits",
        )

        handoff = service.get_handoff(started.session.work.id)

        assert handoff["can_act"] is True
        assert handoff["should_ask_user"] is False
        assert handoff["next_step"]["kind"] == "observe"
        assert handoff["blocking_questions"] == []
        assert handoff["action_readiness"]["can_act"] is True
        assert handoff["loop_progress"]["current_stage"] == "execution"
        assert "clarification" not in handoff["loop_progress"]["attention_stages"]
        assert handoff["workflow_guidance"]["primary_intent"] == "execute_step"
        assert handoff["workflow_guidance"]["requires_confirmation"] is True
        assert handoff["next_action_summary"]["intent"] == "execute_step"
        assert handoff["next_action_summary"]["readiness_score"] == 90
        assert handoff["workflow_health"]["state"] == "ready"
        assert "Requires confirmation: true" in handoff["handoff_prompt"]
        assert "Next action summary:" in handoff["handoff_prompt"]
        assert "Workflow health:" in handoff["handoff_prompt"]

    def test_handoff_includes_guidance_target_for_unresolved_resource(self, tmp_path):
        """Test handoff prompt names the resource guidance should ask about."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.open_resource(
            ready.session.work.id,
            title="paper.pdf",
            uri_or_path="/work/paper.pdf",
            description="User opened a paper.",
        )

        handoff = service.get_handoff(ready.session.work.id)

        assert handoff["workflow_guidance"]["primary_intent"] == "clarify_reference"
        assert handoff["workflow_guidance"]["suggested_target"]["title"] == "paper.pdf"
        assert handoff["context_inventory"]["unresolved_resources"][-1]["title"] == "paper.pdf"
        assert "Separate core claims" in handoff["workflow_guidance"]["inspection_hints"][1]
        assert "Suggested target: pdf paper.pdf" in handoff["handoff_prompt"]
        assert "Inspection hints:" in handoff["handoff_prompt"]
        assert "Decision options: 核心依据, 背景材料, 提取部分内容" in (
            handoff["handoff_prompt"]
        )
        assert "Unresolved resources: paper.pdf" in handoff["handoff_prompt"]
        assert "Action plan:" in handoff["handoff_prompt"]
        assert "Display message: 先确认 paper.pdf 在任务里的作用。" in (
            handoff["handoff_prompt"]
        )

    def test_handoff_prompt_clips_long_context(self, tmp_path):
        """Test long context snippets do not dominate the handoff prompt."""
        service = WorkflowService(base_dir=tmp_path)
        ready = _make_ready_workflow(service)
        service.add_context(
            ready.session.work.id,
            "Important context. " * 80,
            title="Long Context",
        )

        handoff = service.get_handoff(ready.session.work.id)

        assert "Long Context:" in handoff["handoff_prompt"]
        assert "..." in handoff["handoff_prompt"]
        assert len(handoff["handoff_prompt"]) < 5000

    def test_service_result_to_dict(self, tmp_path):
        """Test service results can be serialized for external callers."""
        service = WorkflowService(base_dir=tmp_path)

        result = service.start_workflow("Continue research")
        data = result.to_dict()

        assert data["session_id"] == result.session.work.id
        assert data["turn"]["kind"] == result.turn.kind.value
        assert data["saved_path"]
