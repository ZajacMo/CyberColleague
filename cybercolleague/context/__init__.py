"""Context intake primitives for desktop collaboration sessions."""

from .capture_store import CaptureRecord, CaptureStore
from .desktop_observer import DesktopEvent, DesktopEventType, DesktopObserver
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
    infer_context_role,
    infer_context_source,
)
from .material_reader import (
    ImageReader,
    MaterialReader,
    OfficeArchiveReader,
    PdfReader,
    ReadResult,
    TextFileReader,
    WebpageReader,
    default_readers,
    read_material,
)
from .observer import FakeObserver, ObservedSignal, Observer
from .ocr import NullExtractor, TesseractExtractor, TextExtractor, default_text_extractor
from .screen_observer import ScreenObserver
from .vision import (
    AnthropicVisionModel,
    NullVisionModel,
    VisionModel,
    VisionSummary,
    default_vision_model,
)

__all__ = [
    "AnthropicVisionModel",
    "CaptureRecord",
    "CaptureStore",
    "DesktopEvent",
    "DesktopEventType",
    "DesktopObserver",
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
    "ImageReader",
    "IntakeDepth",
    "MaterialReader",
    "OfficeArchiveReader",
    "NullExtractor",
    "NullVisionModel",
    "ObservedSignal",
    "Observer",
    "PdfReader",
    "ReadResult",
    "ScreenObserver",
    "TesseractExtractor",
    "TextExtractor",
    "TextFileReader",
    "VisionModel",
    "VisionSummary",
    "WORK_MATERIAL_SOURCES",
    "WebpageReader",
    "WorkspaceContext",
    "default_readers",
    "default_text_extractor",
    "default_vision_model",
    "infer_context_role",
    "infer_context_source",
    "read_material",
]
