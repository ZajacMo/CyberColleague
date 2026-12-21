"""Workflow primitives for ongoing desktop collaboration tasks."""

from .brain import BrainMemoryLayer, BrainPhase, BrainSession, as_brain_session
from .clarification import ClarificationQuestion, generate_clarifying_questions
from .clarification_policy import (
    generate_session_questions,
    get_active_session_questions,
    get_pending_session_questions,
    get_required_session_questions,
    record_session_question_asked,
)
from .coordinator import coordinate_collaboration
from .deep_reading import DeepReader, DeepReadResult
from .digestion import (
    ClarificationStyle,
    DigestionQueue,
    generate_digestion_questions,
    should_flush_queue,
    should_surface_now,
)
from .engine import WorkflowEngine, WorkflowTurn, WorkflowTurnKind
from .execution_boundary import (
    ALLOWED_DIMENSIONS,
    DEFAULT_BOUNDARY,
    DEFAULT_DIMENSION,
    normalize_boundary,
    requires_confirmation,
)
from .information_checklist import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    IntakeDelta,
    IntakeReadinessAssessment,
    SlotSource,
    SlotStatus,
)
from .intake_queue import IntakeQueue
from .live_session import LiveSession
from .observation import ObservationIngestor
from .observation_scheduler import ObservationScheduler
from .planning import PlanStep, StepKind, TaskPlan, build_initial_plan
from .readiness import (
    DEFAULT_DIMENSIONS,
    DEFAULT_HARD_GATES,
    DEFAULT_KEY_TO_DIMENSION,
    ReadinessDimension,
    ReadinessResult,
    score_readiness,
)
from .sample_handoff import (
    populate_sample_handoff,
    resolve_sample_handoff,
    runtime_diagnostics,
)
from .session import WorkflowSession
from .snapshot import WorkflowSnapshot, build_workflow_snapshot, restore_workflow_session
from .state import TaskStatus, WorkSession
from .status import build_workflow_status

__all__ = [
    "ALLOWED_DIMENSIONS",
    "BrainMemoryLayer",
    "BrainPhase",
    "BrainSession",
    "ChecklistEngine",
    "ClarificationQuestion",
    "ClarificationStyle",
    "DEFAULT_BOUNDARY",
    "DEFAULT_DIMENSION",
    "DEFAULT_DIMENSIONS",
    "DEFAULT_HARD_GATES",
    "DEFAULT_KEY_TO_DIMENSION",
    "DeepReadResult",
    "DeepReader",
    "DigestionQueue",
    "InfoSlot",
    "InformationChecklist",
    "IntakeDelta",
    "IntakeReadinessAssessment",
    "IntakeQueue",
    "LiveSession",
    "ObservationIngestor",
    "ObservationScheduler",
    "PlanStep",
    "ReadinessDimension",
    "ReadinessResult",
    "SlotSource",
    "SlotStatus",
    "StepKind",
    "TaskPlan",
    "TaskStatus",
    "WorkSession",
    "WorkflowEngine",
    "WorkflowSession",
    "WorkflowSnapshot",
    "WorkflowTurn",
    "WorkflowTurnKind",
    "as_brain_session",
    "build_initial_plan",
    "build_workflow_snapshot",
    "build_workflow_status",
    "coordinate_collaboration",
    "generate_clarifying_questions",
    "generate_digestion_questions",
    "generate_session_questions",
    "get_active_session_questions",
    "get_pending_session_questions",
    "get_required_session_questions",
    "normalize_boundary",
    "populate_sample_handoff",
    "record_session_question_asked",
    "requires_confirmation",
    "resolve_sample_handoff",
    "restore_workflow_session",
    "runtime_diagnostics",
    "score_readiness",
    "should_flush_queue",
    "should_surface_now",
]
