"""State primitives for long-running collaborative work sessions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any


class TaskStatus(Enum):
    """Lifecycle states for a collaborative task."""

    NEW = auto()
    UNDERSTANDING = auto()
    NEEDS_CLARIFICATION = auto()
    DIGESTING = auto()
    READY_TO_ACT = auto()
    ACTING = auto()
    VERIFYING = auto()
    NEEDS_REVIEW = auto()
    DELIVERED = auto()
    WAITING_FOR_USER = auto()
    DONE = auto()
    ERROR = auto()


DEFAULT_INTERRUPT_BUDGET = 5


@dataclass
class WorkSession:
    """Shared state for one user goal across dialogue, observation, and tools."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    goal: str = ""
    status: TaskStatus = TaskStatus.NEW
    known_facts: dict[str, Any] = field(default_factory=dict)
    open_questions: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    completed_steps: list[str] = field(default_factory=list)
    pending_steps: list[str] = field(default_factory=list)
    interrupt_budget: int = DEFAULT_INTERRUPT_BUDGET
    interrupts_used: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def set_goal(self, goal: str) -> None:
        """Set or update the user's goal."""
        self.goal = goal.strip()
        self._touch()

    def transition(self, new_status: TaskStatus) -> None:
        """Move the session to a new workflow status."""
        self.status = new_status
        self._touch()

    def add_fact(self, key: str, value: Any) -> None:
        """Record a known fact about the task or user context."""
        self.known_facts[key] = value
        self._touch()

    def add_question(self, question: str) -> None:
        """Track a question that still needs user input."""
        if question not in self.open_questions:
            self.open_questions.append(question)
            self._touch()

    def resolve_question(self, question: str) -> None:
        """Remove a question once the user has answered it."""
        if question in self.open_questions:
            self.open_questions.remove(question)
            self._touch()

    def add_assumption(self, assumption: str) -> None:
        """Record an assumption the assistant is currently making."""
        if assumption not in self.assumptions:
            self.assumptions.append(assumption)
            self._touch()

    def add_pending_step(self, step: str) -> None:
        """Add a planned step that has not been completed yet."""
        if step not in self.pending_steps:
            self.pending_steps.append(step)
            self._touch()

    def replace_pending_steps(self, steps: list[str]) -> None:
        """Replace the remaining plan while preserving completed work."""
        normalized: list[str] = []
        for step in steps:
            value = step.strip()
            if value and value not in normalized and value not in self.completed_steps:
                normalized.append(value)
        self.pending_steps = normalized
        self._touch()

    def complete_step(self, step: str) -> None:
        """Mark a planned step as completed."""
        if step in self.pending_steps:
            self.pending_steps.remove(step)
        if step not in self.completed_steps:
            self.completed_steps.append(step)
        self._touch()

    def record_interrupt(self) -> int:
        """Increment the interrupt counter and return the remaining budget."""
        self.interrupts_used += 1
        self._touch()
        return self.interrupts_remaining()

    def interrupts_remaining(self) -> int:
        """Return how many interrupts the assistant still has left."""
        return max(0, self.interrupt_budget - self.interrupts_used)

    def set_interrupt_budget(self, budget: int) -> None:
        """Adjust the maximum allowed interrupts for this session."""
        if budget < 0:
            raise ValueError("interrupt_budget must be non-negative")
        self.interrupt_budget = budget
        self._touch()

    def to_dict(self) -> dict[str, Any]:
        """Serialize this work session to a JSON-friendly dict."""
        return {
            "id": self.id,
            "goal": self.goal,
            "status": self.status.name,
            "known_facts": self.known_facts,
            "open_questions": self.open_questions,
            "assumptions": self.assumptions,
            "completed_steps": self.completed_steps,
            "pending_steps": self.pending_steps,
            "interrupt_budget": self.interrupt_budget,
            "interrupts_used": self.interrupts_used,
            "interrupts_remaining": self.interrupts_remaining(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkSession:
        """Restore a work session from a serialized dict."""
        return cls(
            id=data["id"],
            goal=data.get("goal", ""),
            status=TaskStatus[data.get("status", TaskStatus.NEW.name)],
            known_facts=data.get("known_facts", {}),
            open_questions=data.get("open_questions", []),
            assumptions=data.get("assumptions", []),
            completed_steps=data.get("completed_steps", []),
            pending_steps=data.get("pending_steps", []),
            interrupt_budget=data.get("interrupt_budget", DEFAULT_INTERRUPT_BUDGET),
            interrupts_used=data.get("interrupts_used", 0),
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
        )

    def _touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)
