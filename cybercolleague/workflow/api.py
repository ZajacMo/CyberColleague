"""FastAPI router for workflow service operations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from cybercolleague.context import ContextImportance, ContextRole, ContextSource

from .brain import BrainMemoryLayer, BrainPhase
from .service import WorkflowService

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class StartWorkflowRequest(BaseModel):
    goal: str = ""


class StartBrainRequest(BaseModel):
    goal: str = ""


class UpdateGoalRequest(BaseModel):
    goal: str


class AddContextRequest(BaseModel):
    text: str
    title: str = ""
    role: str = ContextRole.IMPORTANT_NOTE.value
    importance: str = ContextImportance.HIGH.value
    pinned: bool = True


class AddReferenceRequest(BaseModel):
    source: str = ""
    text: str
    title: str = ""
    path: str = ""
    mime_type: str = ""
    role: str = ContextRole.REFERENCE.value
    importance: str = ContextImportance.MEDIUM.value
    pinned: bool = False


class SetContextPinRequest(BaseModel):
    pinned: bool


class UpdateContextItemRequest(BaseModel):
    role: str | None = None
    importance: str | None = None
    pinned: bool | None = None
    note: str = ""


class OpenResourceRequest(BaseModel):
    source: str = ""
    title: str = ""
    path: str = ""
    text: str = ""
    mime_type: str = ""
    role: str = ContextRole.REFERENCE.value
    importance: str = ContextImportance.MEDIUM.value
    pinned: bool = False


class AnswerQuestionRequest(BaseModel):
    question_id: str
    answer: str


class CheckpointRequest(BaseModel):
    text: str
    title: str = "Workflow checkpoint"
    importance: str = ContextImportance.HIGH.value
    completed_step: str = ""


class ToolRequestRecord(BaseModel):
    tool_name: str
    summary: str = ""
    reason: str = ""
    input_preview: str = ""
    correlation_id: str = ""


class ToolResultRecord(BaseModel):
    tool_name: str
    summary: str
    success: bool = True
    output_preview: str = ""
    correlation_id: str = ""


class VerificationRecord(BaseModel):
    summary: str
    success: bool = True
    evidence: str = ""
    completed_step: str = ""


class DeliveryRecord(BaseModel):
    summary: str
    result_preview: str = ""


class ReviewRecord(BaseModel):
    summary: str
    decision: str
    next_step: str = ""


class BrainPhaseRequest(BaseModel):
    phase: str


class BrainMemoryRequest(BaseModel):
    text: str
    layer: str
    phase: str | None = None
    title: str = ""
    role: str = ContextRole.IMPORTANT_NOTE.value
    source: str = ContextSource.USER_TEXT.value
    importance: str = ContextImportance.MEDIUM.value
    pinned: bool = True
    metadata: dict[str, object] | None = None


def get_workflow_service() -> WorkflowService:
    """Return the workflow service used by API endpoints."""
    return WorkflowService()


def _parse_enum(enum_type, value: str, field_name: str):
    try:
        return enum_type(value)
    except ValueError as exc:
        allowed = ", ".join(item.value for item in enum_type)
        raise HTTPException(
            status_code=422,
            detail=f"Invalid {field_name}: {value!r}. Expected one of: {allowed}",
        ) from exc


def _parse_context_source(value: str) -> ContextSource:
    if not value:
        return ContextSource.UNKNOWN
    return _parse_enum(ContextSource, value, "source")


def _parse_brain_phase(value: str | None) -> BrainPhase | None:
    if value is None:
        return None
    return _parse_enum(BrainPhase, value, "phase")


def _run_service_call(action):
    try:
        return action()
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Workflow session not found",
        ) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("")
async def start_workflow(
    request: StartWorkflowRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Start a workflow."""
    return _run_service_call(
        lambda: service.start_workflow(goal=request.goal).to_dict()
    )


@router.post("/brain")
async def start_brain(
    request: StartBrainRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Start a shared brain session."""
    return _run_service_call(lambda: service.start_brain(goal=request.goal).to_dict())


@router.get("")
async def list_workflows(service: WorkflowService = Depends(get_workflow_service)):
    """List workflows."""
    return _run_service_call(lambda: {"workflows": service.list_workflows()})


@router.get("/brain/latest")
async def get_latest_brain_handoff(
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get the latest shared brain handoff."""
    return _run_service_call(lambda: service.get_brain_handoff())


@router.get("/{session_id}/status")
async def get_workflow_status(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get compact workflow status."""
    return _run_service_call(lambda: service.get_status(session_id))


@router.get("/{session_id}/activity")
async def get_workflow_activity(
    session_id: str,
    limit: int = Query(default=20, ge=0),
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get recent workflow activity events."""
    return _run_service_call(lambda: service.get_activity(session_id, limit=limit))


@router.get("/{session_id}/next")
async def get_workflow_next_action(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get the next assistant-facing workflow action."""
    return _run_service_call(lambda: service.get_next_action(session_id))


@router.get("/{session_id}/handoff")
async def get_workflow_handoff(
    session_id: str,
    activity_limit: int = Query(default=10, ge=0),
    context_limit: int = Query(default=8, ge=0),
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get a compact package for handing the workflow to an agent."""
    return _run_service_call(
        lambda: service.get_handoff(
            session_id,
            activity_limit=activity_limit,
            context_limit=context_limit,
        )
    )


@router.get("/{session_id}/brain")
async def get_brain_handoff(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get the shared brain handoff for a workflow."""
    return _run_service_call(lambda: service.get_brain_handoff(session_id))


@router.get("/{session_id}")
async def get_workflow_snapshot(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Get the persisted full workflow snapshot."""
    return _run_service_call(lambda: service.get_snapshot(session_id))


@router.delete("/{session_id}")
async def delete_workflow(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Delete a persisted workflow session."""
    def action():
        deleted = service.delete_workflow(session_id)
        if not deleted:
            raise FileNotFoundError(session_id)
        return {"session_id": session_id, "deleted": True}

    return _run_service_call(action)


@router.post("/{session_id}/advance")
async def advance_workflow(
    session_id: str,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Advance a workflow."""
    return _run_service_call(lambda: service.advance_workflow(session_id).to_dict())


@router.patch("/{session_id}/goal")
async def update_goal(
    session_id: str,
    request: UpdateGoalRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Update a workflow goal."""
    return _run_service_call(
        lambda: service.update_goal(session_id, request.goal).to_dict()
    )


@router.post("/{session_id}/context")
async def add_context(
    session_id: str,
    request: AddContextRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Add user context to a workflow."""
    return _run_service_call(
        lambda: service.add_context(
            session_id,
            request.text,
            title=request.title,
            role=_parse_enum(ContextRole, request.role, "role"),
            importance=_parse_enum(ContextImportance, request.importance, "importance"),
            pinned=request.pinned,
        ).to_dict()
    )


@router.post("/{session_id}/reference")
async def add_reference(
    session_id: str,
    request: AddReferenceRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Add a reference to a workflow."""
    return _run_service_call(
        lambda: service.add_reference(
            session_id,
            content=request.text,
            source=_parse_context_source(request.source),
            title=request.title,
            uri_or_path=request.path,
            role=_parse_enum(ContextRole, request.role, "role"),
            importance=_parse_enum(ContextImportance, request.importance, "importance"),
            pinned=request.pinned,
            mime_type=request.mime_type,
        ).to_dict()
    )


@router.patch("/{session_id}/context/{item_id}/pin")
async def set_context_pin(
    session_id: str,
    item_id: str,
    request: SetContextPinRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Pin or unpin a workflow context item."""
    return _run_service_call(
        lambda: service.set_context_pin(
            session_id,
            item_id,
            pinned=request.pinned,
        ).to_dict()
    )


@router.patch("/{session_id}/context/{item_id}")
async def update_context_item(
    session_id: str,
    item_id: str,
    request: UpdateContextItemRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Update how a workflow context item should be used."""
    return _run_service_call(
        lambda: service.update_context_item(
            session_id,
            item_id,
            role=(
                _parse_enum(ContextRole, request.role, "role")
                if request.role is not None
                else None
            ),
            importance=(
                _parse_enum(ContextImportance, request.importance, "importance")
                if request.importance is not None
                else None
            ),
            pinned=request.pinned,
            note=request.note,
        ).to_dict()
    )


@router.post("/{session_id}/open")
async def open_resource(
    session_id: str,
    request: OpenResourceRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record a user-opened resource."""
    return _run_service_call(
        lambda: service.open_resource(
            session_id,
            source=_parse_context_source(request.source),
            title=request.title,
            uri_or_path=request.path,
            description=request.text,
            role=_parse_enum(ContextRole, request.role, "role"),
            importance=_parse_enum(ContextImportance, request.importance, "importance"),
            pinned=request.pinned,
            mime_type=request.mime_type,
        ).to_dict()
    )


@router.post("/{session_id}/brain/phase")
async def set_brain_phase(
    session_id: str,
    request: BrainPhaseRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Switch the active shared brain phase."""
    return _run_service_call(
        lambda: service.set_brain_phase(
            session_id,
            _parse_enum(BrainPhase, request.phase, "phase"),
        ).to_dict()
    )


@router.post("/{session_id}/brain/memory")
async def remember_brain_memory(
    session_id: str,
    request: BrainMemoryRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Write shared brain memory."""
    return _run_service_call(
        lambda: service.remember_brain_memory(
            session_id,
            request.text,
            layer=_parse_enum(BrainMemoryLayer, request.layer, "layer"),
            phase=_parse_brain_phase(request.phase),
            title=request.title,
            role=_parse_enum(ContextRole, request.role, "role"),
            source=_parse_context_source(request.source),
            importance=_parse_enum(ContextImportance, request.importance, "importance"),
            pinned=request.pinned,
            metadata=request.metadata,
        ).to_dict()
    )


@router.post("/{session_id}/answer")
async def answer_question(
    session_id: str,
    request: AnswerQuestionRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Answer a workflow clarification question."""
    return _run_service_call(
        lambda: service.answer_question(
            session_id,
            request.question_id,
            request.answer,
        ).to_dict()
    )


@router.post("/{session_id}/checkpoint")
async def record_checkpoint(
    session_id: str,
    request: CheckpointRequest,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record a workflow checkpoint."""
    return _run_service_call(
        lambda: service.record_checkpoint(
            session_id,
            request.text,
            title=request.title,
            importance=_parse_enum(ContextImportance, request.importance, "importance"),
            completed_step=request.completed_step,
        ).to_dict()
    )


@router.post("/{session_id}/tool-request")
async def record_tool_request(
    session_id: str,
    request: ToolRequestRecord,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record that a tool action was requested."""
    return _run_service_call(
        lambda: service.record_tool_request(
            session_id,
            request.tool_name,
            summary=request.summary,
            reason=request.reason,
            input_preview=request.input_preview,
            correlation_id=request.correlation_id,
        ).to_dict()
    )


@router.post("/{session_id}/tool-result")
async def record_tool_result(
    session_id: str,
    request: ToolResultRecord,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record the result of a tool action."""
    return _run_service_call(
        lambda: service.record_tool_result(
            session_id,
            request.tool_name,
            summary=request.summary,
            success=request.success,
            output_preview=request.output_preview,
            correlation_id=request.correlation_id,
        ).to_dict()
    )


@router.post("/{session_id}/verification")
async def record_verification(
    session_id: str,
    request: VerificationRecord,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record verification for a workflow action."""
    return _run_service_call(
        lambda: service.record_verification(
            session_id,
            request.summary,
            success=request.success,
            evidence=request.evidence,
            completed_step=request.completed_step,
        ).to_dict()
    )


@router.post("/{session_id}/delivery")
async def record_delivery(
    session_id: str,
    request: DeliveryRecord,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record a user-facing delivery."""
    return _run_service_call(
        lambda: service.record_delivery(
            session_id,
            request.summary,
            result_preview=request.result_preview,
        ).to_dict()
    )


@router.post("/{session_id}/review")
async def record_review(
    session_id: str,
    request: ReviewRecord,
    service: WorkflowService = Depends(get_workflow_service),
):
    """Record a user review decision."""
    return _run_service_call(
        lambda: service.record_review(
            session_id,
            request.summary,
            decision=request.decision,
            next_step=request.next_step,
        ).to_dict()
    )
