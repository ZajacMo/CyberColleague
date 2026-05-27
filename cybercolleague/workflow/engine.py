"""Workflow engine for advancing a collaborative session through one turn."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .clarification import ClarificationQuestion
from .clarification_policy import (
    generate_session_questions,
    get_required_session_questions,
)
from .planning import TaskPlan
from .session import WorkflowSession


class WorkflowTurnKind(Enum):
    """What the assistant should do next for a workflow turn."""

    NEEDS_GOAL = "needs_goal"
    NEEDS_CLARIFICATION = "needs_clarification"
    READY_TO_ACT = "ready_to_act"


@dataclass
class WorkflowTurn:
    """Decision produced after evaluating one workflow session turn."""

    kind: WorkflowTurnKind
    session_id: str
    plan: TaskPlan
    questions: list[ClarificationQuestion] = field(default_factory=list)
    agent_context: str = ""

    @property
    def next_step_title(self) -> str:
        """Return a human-readable title for the next planned step."""
        if self.plan.next_step is None:
            return ""
        return self.plan.next_step.title


class WorkflowEngine:
    """Central coordinator for clarification, planning, and context packaging."""

    def __init__(self, session: WorkflowSession | None = None):
        self.session = session or WorkflowSession()

    def advance(self) -> WorkflowTurn:
        """Advance the workflow by deciding whether to ask or act next."""
        questions = generate_session_questions(self.session)
        required_questions = get_required_session_questions(self.session)
        plan = self.session.build_initial_plan()
        agent_context = self.session.build_agent_context()

        if not self.session.work.goal.strip():
            return WorkflowTurn(
                kind=WorkflowTurnKind.NEEDS_GOAL,
                session_id=self.session.work.id,
                plan=plan,
                questions=required_questions or questions,
                agent_context=agent_context,
            )

        if required_questions:
            return WorkflowTurn(
                kind=WorkflowTurnKind.NEEDS_CLARIFICATION,
                session_id=self.session.work.id,
                plan=plan,
                questions=required_questions,
                agent_context=agent_context,
            )

        return WorkflowTurn(
            kind=WorkflowTurnKind.READY_TO_ACT,
            session_id=self.session.work.id,
            plan=plan,
            questions=questions,
            agent_context=agent_context,
        )

    def answer_question(self, question_id: str, answer: str) -> None:
        """Apply a user answer through the underlying session."""
        self.session.answer_question(question_id, answer)
