"""Rules for deciding when CyberColleague should ask clarifying questions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .state import WorkSession


class AnswerType(Enum):
    """Expected shape of an answer to a clarification question."""

    FREE_TEXT = "free_text"
    CHOICE = "choice"
    CONFIRMATION = "confirmation"


class InterruptCost(Enum):
    """How disruptive asking this question is to the user.

    Used by the workflow guidance layer together with the session's
    interrupt budget to decide whether to actually surface the question
    or quietly defer it.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class ClarificationQuestion:
    """A user-facing question that unlocks the next workflow step."""

    id: str
    question: str
    reason: str
    required: bool = True
    answer_type: AnswerType = AnswerType.FREE_TEXT
    interrupt_cost: InterruptCost = InterruptCost.MEDIUM


_VAGUE_GOALS = {
    "help",
    "帮我",
    "看一下",
    "做一下",
    "继续",
    "优化",
    "修改",
    "改一下",
}


def generate_clarifying_questions(session: WorkSession) -> list[ClarificationQuestion]:
    """Generate the minimum useful questions for the current work session."""
    questions: list[ClarificationQuestion] = []
    goal = session.goal.strip()

    if not goal:
        questions.append(
            ClarificationQuestion(
                id="missing_goal",
                question="你希望我完成什么具体目标？",
                reason="A workflow needs a concrete goal before planning or tool use.",
                interrupt_cost=InterruptCost.HIGH,
            )
        )
        return questions

    if _is_vague_goal(goal):
        questions.append(
            ClarificationQuestion(
                id="vague_goal",
                question="你希望我产出代码、文档、分析，还是操作步骤？",
                reason="The current goal is too broad to choose a next action confidently.",
                interrupt_cost=InterruptCost.HIGH,
            )
        )

    if "project_scope" not in session.known_facts:
        questions.append(
            ClarificationQuestion(
                id="missing_project_scope",
                question="这个任务是针对整个项目，还是某个具体模块？",
                reason="Knowing the scope keeps changes small and prevents scattered edits.",
                required=False,
                answer_type=AnswerType.CHOICE,
                interrupt_cost=InterruptCost.LOW,
            )
        )

    return questions


def _is_vague_goal(goal: str) -> bool:
    normalized = goal.strip().lower()
    if normalized in _VAGUE_GOALS:
        return True
    return len(normalized) < 6
