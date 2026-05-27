"""Planning primitives for turning a work session into concrete next steps."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .clarification import generate_clarifying_questions
from .state import TaskStatus, WorkSession


class StepKind(Enum):
    """Kinds of steps a workflow can ask the assistant to perform."""

    ASK_USER = "ask_user"
    OBSERVE = "observe"
    PLAN = "plan"
    USE_TOOL = "use_tool"
    VERIFY = "verify"
    DELIVER = "deliver"


@dataclass
class PlanStep:
    """One actionable step in a collaborative workflow plan."""

    title: str
    kind: StepKind
    description: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    done: bool = False

    def complete(self) -> None:
        """Mark this plan step as completed."""
        self.done = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize this plan step to a JSON-friendly dict."""
        return {
            "id": self.id,
            "title": self.title,
            "kind": self.kind.value,
            "description": self.description,
            "done": self.done,
        }


@dataclass
class TaskPlan:
    """A small ordered plan for the current work session."""

    session_id: str
    steps: list[PlanStep] = field(default_factory=list)

    @property
    def next_step(self) -> PlanStep | None:
        """Return the first incomplete step."""
        for step in self.steps:
            if not step.done:
                return step
        return None

    def add_step(self, step: PlanStep) -> None:
        """Append a step to the plan."""
        self.steps.append(step)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the task plan to a JSON-friendly dict."""
        return {
            "session_id": self.session_id,
            "steps": [step.to_dict() for step in self.steps],
            "next_step": self.next_step.to_dict() if self.next_step else None,
        }


def build_initial_plan(session: WorkSession) -> TaskPlan:
    """Build a minimal plan from the current workflow state."""
    questions = generate_clarifying_questions(session)
    plan = TaskPlan(session_id=session.id)

    required_questions = [question for question in questions if question.required]
    if required_questions:
        session.transition(TaskStatus.NEEDS_CLARIFICATION)
        for question in required_questions:
            session.add_question(question.question)
            plan.add_step(
                PlanStep(
                    title=question.question,
                    kind=StepKind.ASK_USER,
                    description=question.reason,
                )
            )
        return plan

    session.transition(TaskStatus.READY_TO_ACT)
    plan.add_step(
        PlanStep(
            title="Observe current context",
            kind=StepKind.OBSERVE,
            description="Collect the local screen, project, or conversation context needed for the task.",
        )
    )
    plan.add_step(
        PlanStep(
            title="Choose the next concrete action",
            kind=StepKind.PLAN,
            description="Convert the goal and observed context into the smallest useful action.",
        )
    )
    plan.add_step(
        PlanStep(
            title="Execute the next action",
            kind=StepKind.USE_TOOL,
            description="Use an approved tool or code change to advance the task.",
        )
    )
    plan.add_step(
        PlanStep(
            title="Verify the result",
            kind=StepKind.VERIFY,
            description="Check that the action worked before continuing or delivering.",
        )
    )
    plan.add_step(
        PlanStep(
            title="Deliver progress",
            kind=StepKind.DELIVER,
            description="Summarize what changed, what was verified, and what remains.",
        )
    )
    return plan
