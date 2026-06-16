"""Application service layer for workflow sessions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cybercolleague.context import (
    ContextEventType,
    ContextImportance,
    ContextRole,
    ContextSource,
)

from .brain import BrainMemoryLayer, BrainPhase, BrainSession, as_brain_session
from .engine import WorkflowEngine, WorkflowTurn
from .guidance import build_next_action_summary, build_workflow_guidance
from .handoff import build_workflow_handoff
from .loop import build_loop_progress
from .persistence import (
    delete_workflow_snapshot,
    list_workflow_snapshots,
    load_workflow_session,
    load_workflow_snapshot_data,
    save_workflow_snapshot,
)
from .session import WorkflowSession
from .snapshot import build_workflow_snapshot
from .status import (
    build_action_readiness,
    build_clarification_summary,
    build_context_inventory,
    build_progress_summary,
    build_workflow_health,
    build_workflow_status,
)


@dataclass
class WorkflowServiceResult:
    """Result returned by workflow service operations."""

    session: WorkflowSession
    turn: WorkflowTurn
    snapshot_data: dict[str, Any]
    saved_path: Path

    def to_dict(self) -> dict[str, Any]:
        """Serialize the result for CLI, API, or UI callers."""
        return {
            "session_id": self.session.work.id,
            "turn": self.turn.to_dict(),
            "snapshot": self.snapshot_data,
            "saved_path": str(self.saved_path),
        }


class WorkflowService:
    """High-level workflow operations for product entry points."""

    def __init__(self, *, base_dir: Path | None = None):
        self.base_dir = base_dir

    def start_workflow(self, goal: str = "") -> WorkflowServiceResult:
        """Create, advance, and persist a new workflow."""
        session = WorkflowSession()
        if goal:
            session.add_user_goal(goal)
        return self._advance_and_save(session)

    def start_brain(self, goal: str = "") -> WorkflowServiceResult:
        """Create, advance, and persist a shared brain session."""
        session = BrainSession()
        session.set_phase(BrainPhase.QUICK_INTAKE)
        if goal:
            session.add_user_goal(goal)
        return self._advance_and_save(session)

    def load_workflow(self, session_id: str) -> WorkflowSession:
        """Load a persisted workflow session."""
        return load_workflow_session(session_id, base_dir=self.base_dir)

    def load_brain(self, session_id: str) -> BrainSession:
        """Load a persisted workflow session as a shared brain session."""
        return as_brain_session(self.load_workflow(session_id))

    def advance_workflow(self, session_id: str) -> WorkflowServiceResult:
        """Load, advance, and persist an existing workflow."""
        return self._advance_and_save(self.load_workflow(session_id))

    def update_goal(self, session_id: str, goal: str) -> WorkflowServiceResult:
        """Update the workflow goal and persist the new turn."""
        session = self.load_workflow(session_id)
        session.add_user_goal(goal)
        return self._advance_and_save(session)

    def add_context(
        self,
        session_id: str,
        content: str,
        *,
        title: str = "",
        role: ContextRole = ContextRole.IMPORTANT_NOTE,
        importance: ContextImportance = ContextImportance.HIGH,
        pinned: bool = True,
    ) -> WorkflowServiceResult:
        """Add user-provided context to a workflow and persist it."""
        session = self.load_workflow(session_id)
        session.add_user_context(
            content,
            title=title,
            role=role,
            importance=importance,
            pinned=pinned,
        )
        return self._advance_and_save(session)

    def add_reference(
        self,
        session_id: str,
        *,
        content: str,
        source: ContextSource = ContextSource.UNKNOWN,
        title: str = "",
        uri_or_path: str = "",
        role: ContextRole = ContextRole.REFERENCE,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = False,
        mime_type: str = "",
    ) -> WorkflowServiceResult:
        """Add a document, note, dataset, webpage, or code reference."""
        session = self.load_workflow(session_id)
        session.add_reference(
            content=content,
            source=source,
            title=title,
            uri_or_path=uri_or_path,
            role=role,
            importance=importance,
            pinned=pinned,
            mime_type=mime_type,
        )
        return self._advance_and_save(session)

    def set_context_pin(
        self,
        session_id: str,
        item_id: str,
        *,
        pinned: bool,
    ) -> WorkflowServiceResult:
        """Pin or unpin a workflow context item."""
        session = self.load_workflow(session_id)
        if not session.context.set_item_pinned(item_id, pinned):
            raise LookupError(f"Context item not found: {item_id}")
        return self._advance_and_save(session)

    def update_context_item(
        self,
        session_id: str,
        item_id: str,
        *,
        role: ContextRole | None = None,
        importance: ContextImportance | None = None,
        pinned: bool | None = None,
        note: str = "",
    ) -> WorkflowServiceResult:
        """Update how a context item should guide the workflow."""
        if (
            role is None
            and importance is None
            and pinned is None
            and not note.strip()
        ):
            raise ValueError("At least one context update field is required")
        session = self.load_workflow(session_id)
        item = session.context.update_item(
            item_id,
            role=role,
            importance=importance,
            pinned=pinned,
            note=note,
        )
        if item is None:
            raise LookupError(f"Context item not found: {item_id}")
        session.events.record(
            ContextEventType.USER_MARKED_IMPORTANT,
            f"Updated context item: {item.title or item.id}",
            source=item.source,
            importance=item.importance,
            context_item_ids=[item.id],
            payload={
                "role": item.role.value,
                "importance": item.importance.value,
                "pinned": item.pinned,
                "note": note,
            },
        )
        return self._advance_and_save(session)

    def open_resource(
        self,
        session_id: str,
        *,
        source: ContextSource = ContextSource.UNKNOWN,
        title: str = "",
        uri_or_path: str = "",
        description: str = "",
        role: ContextRole = ContextRole.REFERENCE,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = False,
        mime_type: str = "",
    ) -> WorkflowServiceResult:
        """Record a resource the user opened or showed while explaining work."""
        session = self.load_workflow(session_id)
        session.record_opened_resource(
            source=source,
            title=title,
            uri_or_path=uri_or_path,
            description=description,
            role=role,
            importance=importance,
            pinned=pinned,
            mime_type=mime_type,
        )
        return self._advance_and_save(session)

    def answer_question(
        self,
        session_id: str,
        question_id: str,
        answer: str,
    ) -> WorkflowServiceResult:
        """Apply a clarification answer and persist the workflow."""
        session = self.load_workflow(session_id)
        session.answer_question(question_id, answer)
        return self._advance_and_save(session)

    def record_checkpoint(
        self,
        session_id: str,
        summary: str,
        *,
        title: str = "Workflow checkpoint",
        importance: ContextImportance = ContextImportance.HIGH,
        completed_step: str = "",
    ) -> WorkflowServiceResult:
        """Record a progress checkpoint and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_checkpoint(
            summary,
            title=title,
            importance=importance,
            completed_step=completed_step,
        )
        return self._advance_and_save(session)

    def record_tool_request(
        self,
        session_id: str,
        tool_name: str,
        *,
        summary: str = "",
        reason: str = "",
        input_preview: str = "",
        correlation_id: str = "",
    ) -> WorkflowServiceResult:
        """Record a requested tool action and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_tool_request(
            tool_name,
            summary=summary,
            reason=reason,
            input_preview=input_preview,
            correlation_id=correlation_id,
        )
        return self._advance_and_save(session)

    def record_tool_result(
        self,
        session_id: str,
        tool_name: str,
        *,
        summary: str,
        success: bool = True,
        output_preview: str = "",
        correlation_id: str = "",
    ) -> WorkflowServiceResult:
        """Record a tool result and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_tool_result(
            tool_name,
            summary=summary,
            success=success,
            output_preview=output_preview,
            correlation_id=correlation_id,
        )
        return self._advance_and_save(session)

    def record_verification(
        self,
        session_id: str,
        summary: str,
        *,
        success: bool = True,
        evidence: str = "",
        completed_step: str = "",
    ) -> WorkflowServiceResult:
        """Record verification of the latest action and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_verification(
            summary,
            success=success,
            evidence=evidence,
            completed_step=completed_step,
        )
        return self._advance_and_save(session)

    def record_delivery(
        self,
        session_id: str,
        summary: str,
        *,
        result_preview: str = "",
    ) -> WorkflowServiceResult:
        """Record a user-facing delivery and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_delivery(summary, result_preview=result_preview)
        return self._advance_and_save(session)

    def record_review(
        self,
        session_id: str,
        summary: str,
        *,
        decision: str,
        next_step: str = "",
    ) -> WorkflowServiceResult:
        """Record a user review decision and persist the workflow."""
        session = self.load_workflow(session_id)
        session.record_review(summary, decision=decision, next_step=next_step)
        return self._advance_and_save(session)

    def set_brain_phase(
        self,
        session_id: str,
        phase: BrainPhase,
    ) -> WorkflowServiceResult:
        """Switch the active phase for a shared brain session."""
        session = self.load_brain(session_id)
        session.set_phase(phase)
        return self._advance_and_save(session)

    def remember_brain_memory(
        self,
        session_id: str,
        content: str,
        *,
        layer: BrainMemoryLayer,
        phase: BrainPhase | None = None,
        title: str = "",
        role: ContextRole = ContextRole.IMPORTANT_NOTE,
        source: ContextSource = ContextSource.USER_TEXT,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> WorkflowServiceResult:
        """Write memory into the shared brain and persist it."""
        session = self.load_brain(session_id)
        session.remember(
            content,
            layer=layer,
            phase=phase,
            title=title,
            role=role,
            source=source,
            importance=importance,
            pinned=pinned,
            metadata=metadata,
        )
        return self._advance_and_save(session)

    def list_workflows(self) -> list[dict[str, Any]]:
        """List persisted workflows."""
        workflows = list_workflow_snapshots(base_dir=self.base_dir)
        return [
            self._enrich_workflow_listing(workflow)
            for workflow in workflows
        ]

    def get_latest_workflow(self) -> dict[str, Any]:
        """Return the most recently updated persisted workflow listing."""
        workflows = self.list_workflows()
        if not workflows:
            raise FileNotFoundError("No workflow sessions found")
        return max(
            workflows,
            key=lambda workflow: (
                workflow.get("updated_at", ""),
                workflow.get("created_at", ""),
                workflow.get("session_id", ""),
            ),
        )

    def get_status(self, session_id: str) -> dict[str, Any]:
        """Return a compact status view for a persisted workflow."""
        return build_workflow_status(self.load_workflow(session_id))

    def get_snapshot(self, session_id: str) -> dict[str, Any]:
        """Return the persisted full workflow snapshot."""
        return load_workflow_snapshot_data(session_id, base_dir=self.base_dir)

    def get_activity(self, session_id: str, *, limit: int = 20) -> dict[str, Any]:
        """Return recent workflow events for timeline-style views."""
        snapshot = self.get_snapshot(session_id)
        events = snapshot.get("events", {}).get("events", [])
        if limit > 0:
            selected = events[-limit:]
        else:
            selected = events
        return {
            "session_id": session_id,
            "event_count": len(events),
            "events": selected,
        }

    def get_next_action(self, session_id: str) -> dict[str, Any]:
        """Return the next assistant-facing action view for a workflow."""
        snapshot = self.get_snapshot(session_id)
        work = snapshot.get("work", {})
        turn = snapshot.get("turn") or {}
        plan = turn.get("plan") or {}
        questions = turn.get("questions") or []
        blocking_questions = [
            question for question in questions
            if question.get("required")
        ]
        clarification_summary = build_clarification_summary(
            questions,
            required_questions=blocking_questions,
        )
        context_inventory = build_context_inventory(
            snapshot.get("context", {}).get("items", [])
        )
        progress_summary = build_progress_summary(
            work,
            snapshot.get("events", {}).get("events", []),
        )
        loop_progress = build_loop_progress(
            work,
            snapshot.get("context", {}).get("items", []),
            snapshot.get("events", {}).get("events", []),
        )
        turn_kind = turn.get("kind", "")
        action_readiness = build_action_readiness(
            turn_kind=turn_kind,
            workflow_status=work.get("status", ""),
            clarification_summary=clarification_summary,
            context_inventory=context_inventory,
            progress_summary=progress_summary,
        )
        next_step = plan.get("next_step")
        next_step_title = turn.get("next_step_title", "")
        interrupt_budget = work.get("interrupt_budget", 0)
        interrupts_used = work.get("interrupts_used", 0)
        interrupts_remaining = work.get(
            "interrupts_remaining",
            max(0, interrupt_budget - interrupts_used),
        )
        workflow_guidance = build_workflow_guidance(
            status=work.get("status", ""),
            next_step_title=next_step_title,
            known_facts=work.get("known_facts", {}),
            blocking_questions=blocking_questions,
            clarification_summary=clarification_summary,
            context_inventory=context_inventory,
            progress_summary=progress_summary,
            loop_progress=loop_progress,
            action_readiness=action_readiness,
            interrupts_remaining=interrupts_remaining,
        )
        next_action_summary = build_next_action_summary(
            workflow_guidance,
            action_readiness,
        )
        workflow_health = build_workflow_health(
            action_readiness=action_readiness,
            context_inventory=context_inventory,
            progress_summary=progress_summary,
            loop_progress=loop_progress,
        )

        return {
            "session_id": session_id,
            "goal": work.get("goal", ""),
            "status": work.get("status", ""),
            "turn": turn_kind,
            "interrupt_budget": interrupt_budget,
            "interrupts_used": interrupts_used,
            "interrupts_remaining": interrupts_remaining,
            "can_act": action_readiness["can_act"],
            "should_ask_user": (
                bool(blocking_questions)
                or workflow_guidance["should_ask_user"]
                or turn_kind in {"needs_goal", "needs_clarification"}
            ),
            "next_step": next_step,
            "next_step_title": next_step_title,
            "blocking_questions": blocking_questions,
            "active_questions": questions,
            "clarification_summary": clarification_summary,
            "context_inventory": context_inventory,
            "progress_summary": progress_summary,
            "loop_progress": loop_progress,
            "action_readiness": action_readiness,
            "workflow_guidance": workflow_guidance,
            "next_action_summary": next_action_summary,
            "workflow_health": workflow_health,
            "agent_context": turn.get("agent_context") or snapshot.get("agent_context", ""),
        }

    def get_handoff(
        self,
        session_id: str,
        *,
        activity_limit: int = 10,
        context_limit: int = 8,
    ) -> dict[str, Any]:
        """Return a compact handoff package for the next agent action."""
        snapshot = self.get_snapshot(session_id)
        next_action = self.get_next_action(session_id)
        return build_workflow_handoff(
            snapshot,
            next_action,
            activity_limit=activity_limit,
            context_limit=context_limit,
        )

    def resume_workflow(
        self,
        session_id: str = "",
        *,
        activity_limit: int = 10,
        context_limit: int = 8,
    ) -> dict[str, Any]:
        """Return a handoff package for the requested or latest workflow."""
        resolved_session_id = session_id or self.get_latest_workflow()["session_id"]
        return self.get_handoff(
            resolved_session_id,
            activity_limit=activity_limit,
            context_limit=context_limit,
        )

    def get_brain_handoff(self, session_id: str = "") -> dict[str, Any]:
        """Return the shared brain handoff for the requested or latest workflow."""
        resolved_session_id = session_id or self.get_latest_workflow()["session_id"]
        return self.load_brain(resolved_session_id).build_brain_handoff()

    def _enrich_workflow_listing(self, workflow: dict[str, Any]) -> dict[str, Any]:
        session_id = workflow.get("session_id", "")
        if not session_id:
            return workflow
        try:
            next_action = self.get_next_action(session_id)
        except (FileNotFoundError, ValueError, KeyError):
            return workflow
        summary = next_action.get("next_action_summary") or {}
        health = next_action.get("workflow_health") or {}
        return {
            **workflow,
            "can_act": next_action.get("can_act", False),
            "should_ask_user": next_action.get("should_ask_user", True),
            "health_state": health.get("state", ""),
            "health_score": health.get("score", 0),
            "next_intent": summary.get("intent", ""),
            "next_priority": summary.get("priority", ""),
            "conversation_mode": summary.get("conversation_mode", ""),
        }

    def delete_workflow(self, session_id: str) -> bool:
        """Delete a persisted workflow session."""
        return delete_workflow_snapshot(session_id, base_dir=self.base_dir)

    def _advance_and_save(self, session: WorkflowSession) -> WorkflowServiceResult:
        engine = WorkflowEngine(session)
        turn = engine.advance()
        snapshot = build_workflow_snapshot(session, turn)
        saved_path = save_workflow_snapshot(snapshot, base_dir=self.base_dir)
        return WorkflowServiceResult(
            session=session,
            turn=turn,
            snapshot_data=snapshot.to_dict(),
            saved_path=saved_path,
        )
