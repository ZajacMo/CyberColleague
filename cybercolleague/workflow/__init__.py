"""Workflow primitives for ongoing desktop collaboration tasks."""

from .clarification import ClarificationQuestion, generate_clarifying_questions
from .state import TaskStatus, WorkSession

__all__ = [
    "ClarificationQuestion",
    "TaskStatus",
    "WorkSession",
    "generate_clarifying_questions",
]
