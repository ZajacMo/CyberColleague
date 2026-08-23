"""High-level workflow session that binds task state to workspace context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from cybercolleague.context import (
    ContextEventActor,
    ContextEventLog,
    ContextEventStatus,
    ContextEventType,
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    IntakeDepth,
    WorkspaceContext,
    infer_context_role,
    infer_context_source,
)

from .clarification import ClarificationQuestion
from .digestion import (
    ClarificationStyle,
    DigestionQueue,
    should_flush_queue,
    should_surface_now,
)
from .execution_boundary import (
    ALLOWED_DIMENSIONS,
    normalize_boundary,
)
from .planning import PlanStep, StepKind, TaskPlan, build_initial_plan
from .state import TaskStatus, WorkSession


@dataclass
class WorkflowSession:
    """Convenience wrapper for one collaborative work session."""

    work: WorkSession = field(default_factory=WorkSession)
    context: WorkspaceContext | None = None
    events: ContextEventLog | None = None
    digestion: DigestionQueue = field(default_factory=DigestionQueue)

    def __post_init__(self) -> None:
        if self.context is None:
            self.context = WorkspaceContext(session_id=self.work.id)
        if self.events is None:
            self.events = ContextEventLog(session_id=self.work.id)

    def add_user_goal(self, goal: str) -> ContextItem:
        """Set the task goal and record the user's goal as pinned context."""
        self.work.set_goal(goal)
        item = self.context.add_user_note(
            goal,
            title="User goal",
            role=ContextRole.GOAL,
            importance=ContextImportance.CRITICAL,
            pinned=True,
        )
        self.events.record(
            ContextEventType.GOAL_UPDATED,
            goal,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_SPEECH,
            importance=ContextImportance.CRITICAL,
            context_item_ids=[item.id],
        )
        return item

    def add_user_context(
        self,
        content: str,
        *,
        title: str = "",
        role: ContextRole = ContextRole.IMPORTANT_NOTE,
        importance: ContextImportance = ContextImportance.HIGH,
        pinned: bool = True,
    ) -> ContextItem:
        """Record user-provided explanation, priority, or correction."""
        item = self.context.add_user_note(
            content,
            title=title,
            role=role,
            importance=importance,
            pinned=pinned,
        )
        event_type = (
            ContextEventType.USER_MARKED_IMPORTANT
            if pinned or importance in {ContextImportance.HIGH, ContextImportance.CRITICAL}
            else ContextEventType.CONTEXT_ITEM_ADDED
        )
        self.events.record(
            event_type,
            content,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_SPEECH,
            importance=importance,
            context_item_ids=[item.id],
            payload={"title": title, "role": role.value, "pinned": pinned},
        )
        return item

    def record_live_utterance(
        self,
        content: str,
        *,
        sequence: int,
        screen_context_item_id: str = "",
        capture_id: str = "",
        screen_image_path: str = "",
        screen_attached_to_intake: bool = False,
    ) -> ContextItem:
        """Record one speech segment and the screen frame visible at that moment.

        Live intake is an ordered multimodal timeline rather than a pile of chat
        messages.  Keeping the association on both the context item and event lets
        later reasoning reconstruct what "这里" referred to without exposing this
        internal bookkeeping in the product UI.
        """
        normalized = content.strip()
        if not normalized:
            raise ValueError("content is required")
        metadata: dict[str, Any] = {
            "intake_sequence": sequence,
            "capture_id": capture_id,
            "screen_context_item_id": screen_context_item_id,
            "screen_image_path": screen_image_path,
            "screen_attached_to_intake": screen_attached_to_intake,
        }
        item = ContextItem(
            source=ContextSource.USER_SPEECH,
            role=ContextRole.IMPORTANT_NOTE,
            title=f"Live intake segment {sequence}",
            content=normalized,
            importance=ContextImportance.HIGH,
            pinned=True,
            depth=IntakeDepth.GLANCED,
            metadata=metadata,
        )
        self.context.add_item(item)
        linked_item_ids = [item.id]
        if screen_context_item_id:
            linked_item_ids.append(screen_context_item_id)
        self.events.record(
            ContextEventType.USER_SAID,
            normalized,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_SPEECH,
            importance=ContextImportance.HIGH,
            context_item_ids=linked_item_ids,
            payload=metadata,
            correlation_id=f"live-intake-{sequence}",
        )
        return item

    def add_reference(
        self,
        *,
        content: str,
        source: ContextSource = ContextSource.UNKNOWN,
        title: str = "",
        uri_or_path: str = "",
        role: ContextRole = ContextRole.REFERENCE,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = False,
        mime_type: str = "",
    ) -> ContextItem:
        """Record a file, webpage, note, dataset, or other task reference."""
        resolved_source = source
        if resolved_source == ContextSource.UNKNOWN:
            resolved_source = infer_context_source(
                uri_or_path=uri_or_path,
                title=title,
                mime_type=mime_type,
            )
        item = ContextItem(
            source=resolved_source,
            role=role,
            title=title,
            content=content,
            uri_or_path=uri_or_path,
            importance=importance,
            pinned=pinned,
            depth=IntakeDepth.GLANCED,
            metadata={"mime_type": mime_type} if mime_type else {},
        )
        self.context.add_item(item)
        self.events.record(
            ContextEventType.REFERENCE_ADDED,
            content,
            actor=ContextEventActor.USER,
            source=resolved_source,
            importance=importance,
            context_item_ids=[item.id],
            resource_uri=uri_or_path,
            payload={
                "title": title,
                "role": role.value,
                "pinned": pinned,
                "mime_type": mime_type,
            },
        )
        return item

    def record_opened_resource(
        self,
        *,
        source: ContextSource = ContextSource.UNKNOWN,
        title: str = "",
        uri_or_path: str = "",
        description: str = "",
        role: ContextRole = ContextRole.REFERENCE,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = False,
        mime_type: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> ContextItem:
        """Record a resource the user opened or showed during work."""
        resolved_source = source
        if resolved_source == ContextSource.UNKNOWN:
            resolved_source = infer_context_source(
                uri_or_path=uri_or_path,
                title=title,
                mime_type=mime_type,
            )
        content = description or "User opened or showed this resource."
        item_metadata = dict(metadata or {})
        if mime_type:
            item_metadata["mime_type"] = mime_type
        item = ContextItem(
            source=resolved_source,
            role=role,
            title=title,
            content=content,
            uri_or_path=uri_or_path,
            importance=importance,
            pinned=pinned,
            depth=IntakeDepth.GLANCED,
            metadata=item_metadata,
        )
        self.context.add_item(item)
        event = self.events.record_resource_opened(
            title,
            source=resolved_source,
            resource_uri=uri_or_path,
            importance=importance,
            payload={
                "description": description,
                "mime_type": mime_type,
                "metadata": item_metadata,
            },
        )
        event.link_context_item(item.id)
        return item

    def record_checkpoint(
        self,
        summary: str,
        *,
        title: str = "Workflow checkpoint",
        importance: ContextImportance = ContextImportance.HIGH,
        completed_step: str = "",
    ) -> ContextItem:
        """Record a durable progress checkpoint for the workflow."""
        item = self.add_user_context(
            summary,
            title=title,
            role=ContextRole.CURRENT_STATE,
            importance=importance,
            pinned=True,
        )
        if completed_step:
            self.work.complete_step(completed_step)
        self.events.record(
            ContextEventType.CHECKPOINT_RECORDED,
            summary,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_TEXT,
            importance=importance,
            context_item_ids=[item.id],
            payload={"title": title, "completed_step": completed_step},
        )
        return item

    def record_tool_request(
        self,
        tool_name: str,
        *,
        summary: str = "",
        reason: str = "",
        input_preview: str = "",
        correlation_id: str = "",
    ):
        """Record that a tool action was requested or planned."""
        label = summary or f"Requested tool: {tool_name}"
        self.work.transition(TaskStatus.ACTING)
        self.work.add_pending_step(label)
        return self.events.record(
            ContextEventType.TOOL_REQUESTED,
            label,
            actor=ContextEventActor.ASSISTANT,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.MEDIUM,
            payload={
                "tool_name": tool_name,
                "reason": reason,
                "input_preview": input_preview,
            },
            correlation_id=correlation_id or tool_name,
        )

    def record_tool_result(
        self,
        tool_name: str,
        *,
        summary: str,
        success: bool = True,
        output_preview: str = "",
        correlation_id: str = "",
    ):
        """Record the result of a tool action."""
        label = summary or f"Tool result: {tool_name}"
        if success:
            step_to_complete = self._step_for_tool_result(
                tool_name,
                correlation_id=correlation_id,
                fallback=label,
            )
            self.work.complete_step(step_to_complete)
            self.work.transition(TaskStatus.VERIFYING)
        else:
            self.work.transition(TaskStatus.NEEDS_REVIEW)
        return self.events.record(
            ContextEventType.TOOL_RESULT_RECORDED,
            summary,
            actor=ContextEventActor.TOOL,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.MEDIUM if success else ContextImportance.HIGH,
            status=ContextEventStatus.RECORDED if success else ContextEventStatus.ERROR,
            payload={
                "tool_name": tool_name,
                "success": success,
                "output_preview": output_preview,
            },
            correlation_id=correlation_id or tool_name,
        )

    def _step_for_tool_result(
        self,
        tool_name: str,
        *,
        correlation_id: str,
        fallback: str,
    ) -> str:
        resolved_id = correlation_id or tool_name
        for event in reversed(self.events.events):
            if (
                event.event_type == ContextEventType.TOOL_REQUESTED
                and event.correlation_id == resolved_id
            ):
                return event.summary
        return self.work.pending_steps[-1] if self.work.pending_steps else fallback

    def record_verification(
        self,
        summary: str,
        *,
        success: bool = True,
        evidence: str = "",
        completed_step: str = "",
    ):
        """Record verification after an action or tool result."""
        if success and completed_step:
            self.work.complete_step(completed_step)
        self.work.transition(TaskStatus.READY_TO_ACT if success else TaskStatus.NEEDS_REVIEW)
        return self.events.record(
            ContextEventType.VERIFICATION_RECORDED,
            summary,
            actor=ContextEventActor.ASSISTANT,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.MEDIUM if success else ContextImportance.HIGH,
            status=ContextEventStatus.RECORDED if success else ContextEventStatus.NEEDS_REVIEW,
            payload={
                "success": success,
                "evidence": evidence,
                "completed_step": completed_step,
            },
        )

    def record_delivery(
        self,
        summary: str,
        *,
        result_preview: str = "",
    ):
        """Record final or user-facing delivery of work."""
        if self.work.pending_steps:
            remaining = "、".join(self.work.pending_steps[:3])
            if len(self.work.pending_steps) > 3:
                remaining += f"，以及另外 {len(self.work.pending_steps) - 3} 项"
            raise ValueError(
                f"delivery requires every planned step to finish; remaining: {remaining}"
            )
        self.work.transition(TaskStatus.DELIVERED)
        return self.events.record(
            ContextEventType.DELIVERY_RECORDED,
            summary,
            actor=ContextEventActor.ASSISTANT,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.HIGH,
            payload={"result_preview": result_preview},
        )

    def record_review(
        self,
        summary: str,
        *,
        decision: str,
        next_step: str = "",
    ):
        """Record a user review decision after verification or delivery."""
        normalized = decision.strip().lower()
        allowed = {"approved", "changes_requested", "blocked", "rejected"}
        if normalized not in allowed:
            raise ValueError(
                "review decision must be one of: approved, changes_requested, blocked, rejected"
            )

        if normalized == "approved":
            self.work.transition(TaskStatus.DONE)
        elif normalized == "changes_requested":
            self.work.transition(TaskStatus.READY_TO_ACT)
            if next_step:
                self.work.add_pending_step(next_step)
        elif normalized == "blocked":
            self.work.transition(TaskStatus.WAITING_FOR_USER)
            if next_step:
                self.work.add_question(next_step)
        else:
            self.work.transition(TaskStatus.NEEDS_REVIEW)

        return self.events.record(
            ContextEventType.REVIEW_RECORDED,
            summary,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_TEXT,
            importance=ContextImportance.HIGH,
            status=(
                ContextEventStatus.APPLIED
                if normalized in {"approved", "changes_requested"}
                else ContextEventStatus.NEEDS_REVIEW
            ),
            payload={
                "decision": normalized,
                "next_step": next_step,
            },
        )

    def set_execution_boundary(self, dimension: str, mode: str) -> dict[str, str]:
        """Update a single execution boundary dimension and persist the merged map."""
        if dimension not in ALLOWED_DIMENSIONS:
            raise ValueError(
                f"Unknown execution boundary dimension: {dimension!r}. "
                f"Allowed: {', '.join(ALLOWED_DIMENSIONS)}"
            )
        if mode not in {"auto", "ask"}:
            raise ValueError(f"Execution boundary mode must be 'auto' or 'ask', got {mode!r}")
        current = normalize_boundary(self.work.known_facts.get("execution_boundary"))
        current[dimension] = mode
        self.work.add_fact("execution_boundary", current)
        return current

    def get_execution_boundary(self) -> dict[str, str]:
        """Return the current execution boundary as a complete dimension map."""
        return normalize_boundary(self.work.known_facts.get("execution_boundary"))

    def answer_question(self, question_id: str, answer: str) -> ContextItem | None:
        """Apply a user's answer to a known clarification question."""
        normalized = answer.strip()
        if not normalized:
            return None

        self.events.record_user_answered(
            normalized,
            correlation_id=question_id,
        )
        self.work.record_interrupt()
        for event in self.events.get_by_correlation(question_id):
            if event.event_type == ContextEventType.ASSISTANT_ASKED:
                event.mark_applied()
                self.work.resolve_question(event.summary)

        if question_id == "missing_goal":
            return self.add_user_goal(normalized)
        if question_id == "missing_project_scope":
            self.work.add_fact("project_scope", normalized)
            return self.add_user_context(
                normalized,
                title="Project scope",
                role=ContextRole.CONSTRAINT,
                importance=ContextImportance.HIGH,
                pinned=True,
            )
        if question_id == "missing_expected_output":
            self.work.add_fact("expected_output", normalized)
            return self.add_user_context(
                normalized,
                title="Expected output",
                role=ContextRole.GOAL,
                importance=ContextImportance.HIGH,
                pinned=True,
            )
        if question_id == "missing_execution_boundary":
            self.work.add_fact("execution_boundary", normalized)
            return self.add_user_context(
                normalized,
                title="Execution boundary",
                role=ContextRole.CONSTRAINT,
                importance=ContextImportance.CRITICAL,
                pinned=True,
            )
        if question_id == "missing_core_context":
            return self.add_user_context(
                normalized,
                title="Core context",
                role=ContextRole.IMPORTANT_NOTE,
                importance=ContextImportance.HIGH,
                pinned=True,
            )
        if question_id == "reference_role_unclear":
            self.apply_reference_role_answer(normalized)
            return self.add_user_context(
                normalized,
                title="Reference role",
                role=ContextRole.IMPORTANT_NOTE,
                importance=ContextImportance.HIGH,
                pinned=True,
            )

        return self.add_user_context(
            normalized,
            title=f"Answer: {question_id}",
            role=ContextRole.IMPORTANT_NOTE,
            importance=ContextImportance.MEDIUM,
            pinned=False,
        )

    def apply_reference_role_answer(self, answer: str) -> ContextItem | None:
        """Apply a free-text role explanation to the latest generic reference."""
        target = self._latest_generic_reference()
        if target is None:
            return None
        inferred_role = infer_context_role(answer)
        if inferred_role == ContextRole.IMPORTANT_NOTE:
            inferred_role = ContextRole.BACKGROUND
        target.role = inferred_role
        target.metadata["role_explanation"] = answer
        self.events.record(
            ContextEventType.CONTEXT_ITEM_ADDED,
            f"Updated reference role: {target.title or target.uri_or_path or target.id}",
            actor=ContextEventActor.SYSTEM,
            source=target.source,
            importance=ContextImportance.MEDIUM,
            context_item_ids=[target.id],
            resource_uri=target.uri_or_path,
            payload={
                "role": inferred_role.value,
                "role_explanation": answer,
            },
        )
        return target

    def _latest_generic_reference(self) -> ContextItem | None:
        for item in reversed(self.context.items):
            if item.role == ContextRole.REFERENCE:
                return item
        return None

    def set_clarification_style(self, style: ClarificationStyle | str) -> ClarificationStyle:
        """Set how eagerly the assistant interrupts during this session."""
        if isinstance(style, str):
            style = ClarificationStyle(style)
        self.digestion.style = style
        return style

    def begin_digestion(self) -> list[ClarificationQuestion]:
        """Enter the self-reading phase: read glanced material on its own.

        Reads every work artifact that was only glanced during the live talk,
        generates clarifying questions from it, queues them per the session's
        style, and marks the material as studied. Returns any questions that
        should be surfaced immediately (high-cost or INTERRUPT style); the rest
        wait for ``finish_digestion``.
        """
        from .digestion import generate_digestion_questions

        self.work.transition(TaskStatus.DIGESTING)
        self.events.record(
            ContextEventType.CHECKPOINT_RECORDED,
            "Started reading the shared material on its own.",
            actor=ContextEventActor.ASSISTANT,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.MEDIUM,
            payload={"phase": "digestion_start", "style": self.digestion.style.value},
        )

        unstudied = self.context.get_unstudied_material()
        questions = generate_digestion_questions(unstudied)
        surfaced: list[ClarificationQuestion] = []
        for question in questions:
            if self.raise_question(question):
                surfaced.append(question)
        for item in unstudied:
            item.mark_studied()
        return surfaced

    def raise_question(self, question: ClarificationQuestion) -> bool:
        """Raise a clarifying question during work.

        Returns True if it should be surfaced to the user now, False if it was
        held in the digestion queue for a later batched flush. High-cost
        questions and INTERRUPT-style sessions always return True.
        """
        if should_surface_now(
            question,
            style=self.digestion.style,
            status=self.work.status,
        ):
            from .clarification_policy import record_session_question_asked

            self.work.add_question(question.question)
            recorded = record_session_question_asked(self, question.id)
            # Questions discovered while deeply reading material (cost,
            # credentials, conflicting requirements, and similar execution
            # blockers) are intentionally dynamic and are not part of the
            # static clarification-policy catalogue.  They still need a
            # durable correlation id so a restart can restore the exact
            # question and apply the user's spoken answer once, rather than
            # silently losing the blocker or asking it again.
            if recorded is None:
                self.events.record_assistant_asked(
                    question.question,
                    correlation_id=question.id,
                )
            return True

        newly_queued = self.digestion.enqueue(question)
        if newly_queued:
            self.events.record(
                ContextEventType.ASSISTANT_ASKED,
                question.question,
                actor=ContextEventActor.ASSISTANT,
                source=ContextSource.UNKNOWN,
                importance=ContextImportance.LOW,
                status=ContextEventStatus.NEEDS_REVIEW,
                payload={"deferred": True, "question_id": question.id},
                correlation_id=question.id,
            )
        return False

    def pending_digestion_questions(self) -> list[ClarificationQuestion]:
        """Return the held questions as full objects, in arrival order."""
        return list(self.digestion.questions)

    def finish_digestion(
        self,
        *,
        user_prompted: bool = False,
    ) -> list[ClarificationQuestion]:
        """Finish reading and flush the batched questions in one go.

        Returns the questions to ask the user now. When there is nothing to
        ask, the session moves on to READY_TO_ACT so execution can begin.
        """
        flush = should_flush_queue(
            self.digestion,
            reading_finished=not user_prompted,
            user_prompted=user_prompted,
        )
        questions = self.pending_digestion_questions() if flush else []

        if questions:
            from .clarification_policy import record_session_question_asked

            self.work.transition(TaskStatus.NEEDS_CLARIFICATION)
            for question in questions:
                self.work.add_question(question.question)
                record_session_question_asked(self, question.id)
            self.events.record(
                ContextEventType.ASSISTANT_ASKED,
                f"Asking {len(questions)} batched questions after reading.",
                actor=ContextEventActor.ASSISTANT,
                source=ContextSource.UNKNOWN,
                importance=ContextImportance.HIGH,
                payload={
                    "phase": "digestion_flush",
                    "question_ids": [question.id for question in questions],
                },
            )
        elif self.work.status == TaskStatus.DIGESTING:
            self.work.transition(TaskStatus.READY_TO_ACT)

        self.digestion.clear()
        return questions

    def build_initial_plan(self) -> TaskPlan:
        """Build a task plan from the current work state."""
        from .clarification_policy import (
            get_required_session_questions,
            record_session_question_asked,
        )

        required_questions = get_required_session_questions(self)
        if required_questions:
            plan = TaskPlan(session_id=self.work.id)
            self.work.transition(TaskStatus.NEEDS_CLARIFICATION)
            for question in required_questions:
                self.work.add_question(question.question)
                record_session_question_asked(self, question.id)
                plan.add_step(
                    PlanStep(
                        title=question.question,
                        kind=StepKind.ASK_USER,
                        description=question.reason,
                    )
                )
            self.events.record(
                ContextEventType.PLAN_BUILT,
                f"Built clarification plan with {len(plan.steps)} required questions.",
                actor=ContextEventActor.SYSTEM,
                importance=ContextImportance.HIGH,
                payload={
                    "step_count": len(plan.steps),
                    "step_kinds": [step.kind.value for step in plan.steps],
                    "blocked_by": [question.id for question in required_questions],
                },
            )
            return plan

        previous_status = self.work.status
        plan = build_initial_plan(self.work)
        if previous_status in {
            TaskStatus.ACTING,
            TaskStatus.VERIFYING,
            TaskStatus.NEEDS_REVIEW,
            TaskStatus.DELIVERED,
            TaskStatus.WAITING_FOR_USER,
            TaskStatus.DONE,
            TaskStatus.ERROR,
        }:
            self.work.transition(previous_status)
        self.events.record(
            ContextEventType.PLAN_BUILT,
            f"Built initial plan with {len(plan.steps)} steps.",
            actor=ContextEventActor.SYSTEM,
            importance=ContextImportance.MEDIUM,
            payload={
                "step_count": len(plan.steps),
                "step_kinds": [step.kind.value for step in plan.steps],
            },
        )
        return plan

    def build_agent_context(self, max_items: int = 12) -> str:
        """Build the context block that should be supplied to an agent turn."""
        parts = [
            f"Goal: {self.work.goal or 'unknown'}",
            f"Status: {self.work.status.name}",
            self.context.build_prompt_context(max_items=max_items),
            self.events.to_prompt_timeline(max_events=max_items),
        ]
        if self.work.assumptions:
            parts.append("Assumptions:")
            parts.extend(f"- {assumption}" for assumption in self.work.assumptions)
        if self.work.open_questions:
            parts.append("Open questions:")
            parts.extend(f"- {question}" for question in self.work.open_questions)
        return "\n".join(parts)
