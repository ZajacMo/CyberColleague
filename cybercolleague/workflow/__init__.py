"""Workflow primitives for ongoing desktop collaboration tasks."""

from .clarification import ClarificationQuestion, generate_clarifying_questions
from .clarification_policy import (
    generate_session_questions,
    get_active_session_questions,
    get_pending_session_questions,
    get_required_session_questions,
    record_session_question_asked,
)
from .engine import WorkflowEngine, WorkflowTurn, WorkflowTurnKind
from .execution_boundary import (
    ALLOWED_DIMENSIONS,
    DEFAULT_BOUNDARY,
    DEFAULT_DIMENSION,
    normalize_boundary,
    requires_confirmation,
)
from .planning import PlanStep, StepKind, TaskPlan, build_initial_plan
from .session import WorkflowSession
from .service import WorkflowService, WorkflowServiceResult
from .smoke import run_workflow_smoke
from .snapshot import WorkflowSnapshot, build_workflow_snapshot, restore_workflow_session
from .state import TaskStatus, WorkSession
from .status import build_workflow_status

__all__ = [
    "ALLOWED_DIMENSIONS",
    "ClarificationQuestion",
    "DEFAULT_BOUNDARY",
    "DEFAULT_DIMENSION",
    "PlanStep",
    "StepKind",
    "TaskStatus",
    "TaskPlan",
    "WorkSession",
    "WorkflowEngine",
    "WorkflowService",
    "WorkflowServiceResult",
    "WorkflowSession",
    "WorkflowSnapshot",
    "WorkflowTurn",
    "WorkflowTurnKind",
    "build_initial_plan",
    "build_workflow_snapshot",
    "build_workflow_status",
    "generate_clarifying_questions",
    "get_required_session_questions",
    "get_active_session_questions",
    "get_pending_session_questions",
    "generate_session_questions",
    "normalize_boundary",
    "record_session_question_asked",
    "requires_confirmation",
    "restore_workflow_session",
    "run_workflow_smoke",
]
