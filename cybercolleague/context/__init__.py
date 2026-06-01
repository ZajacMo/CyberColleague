"""Context intake primitives for desktop collaboration sessions."""

from .events import (
    ContextEvent,
    ContextEventActor,
    ContextEventLog,
    ContextEventStatus,
    ContextEventType,
)
from .intake import (
    WORK_MATERIAL_SOURCES,
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    IntakeDepth,
    WorkspaceContext,
    infer_context_source,
    infer_context_role,
)
from .observer import FakeObserver, ObservedSignal, Observer

__all__ = [
    "ContextEvent",
    "ContextEventActor",
    "ContextEventLog",
    "ContextEventStatus",
    "ContextEventType",
    "ContextImportance",
    "ContextItem",
    "ContextRole",
    "ContextSource",
    "FakeObserver",
    "IntakeDepth",
    "ObservedSignal",
    "Observer",
    "WORK_MATERIAL_SOURCES",
    "WorkspaceContext",
    "infer_context_source",
    "infer_context_role",
]
