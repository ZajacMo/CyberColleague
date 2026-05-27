"""High-level workflow session that binds task state to workspace context."""

from __future__ import annotations

from dataclasses import dataclass, field

from cybercolleague.context import (
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    WorkspaceContext,
)

from .planning import TaskPlan, build_initial_plan
from .state import WorkSession


@dataclass
class WorkflowSession:
    """Convenience wrapper for one collaborative work session."""

    work: WorkSession = field(default_factory=WorkSession)
    context: WorkspaceContext | None = None

    def __post_init__(self) -> None:
        if self.context is None:
            self.context = WorkspaceContext(session_id=self.work.id)

    def add_user_goal(self, goal: str) -> ContextItem:
        """Set the task goal and record the user's goal as pinned context."""
        self.work.set_goal(goal)
        return self.context.add_user_note(
            goal,
            title="User goal",
            role=ContextRole.GOAL,
            importance=ContextImportance.CRITICAL,
            pinned=True,
        )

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
        return self.context.add_user_note(
            content,
            title=title,
            role=role,
            importance=importance,
            pinned=pinned,
        )

    def add_reference(
        self,
        *,
        source: ContextSource,
        content: str,
        title: str = "",
        uri_or_path: str = "",
        role: ContextRole = ContextRole.REFERENCE,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = False,
    ) -> ContextItem:
        """Record a file, webpage, note, dataset, or other task reference."""
        item = ContextItem(
            source=source,
            role=role,
            title=title,
            content=content,
            uri_or_path=uri_or_path,
            importance=importance,
            pinned=pinned,
        )
        return self.context.add_item(item)

    def build_initial_plan(self) -> TaskPlan:
        """Build a task plan from the current work state."""
        return build_initial_plan(self.work)

    def build_agent_context(self, max_items: int = 12) -> str:
        """Build the context block that should be supplied to an agent turn."""
        parts = [
            f"Goal: {self.work.goal or 'unknown'}",
            f"Status: {self.work.status.name}",
            self.context.build_prompt_context(max_items=max_items),
        ]
        if self.work.assumptions:
            parts.append("Assumptions:")
            parts.extend(f"- {assumption}" for assumption in self.work.assumptions)
        if self.work.open_questions:
            parts.append("Open questions:")
            parts.extend(f"- {question}" for question in self.work.open_questions)
        return "\n".join(parts)
