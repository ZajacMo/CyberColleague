"""FastAPI web application for meeting management."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from cybercolleague.config import get_settings
from cybercolleague.logging_config import configure_logging
from cybercolleague.meeting.state import MeetingState, MeetingStatus
from cybercolleague.persistence import load_active_meetings, save_meeting, delete_meeting
from cybercolleague.workflow.api import router as workflow_router


# Templates
templates = Jinja2Templates(directory="cybercolleague/ui/templates")


class CreateMeetingRequest(BaseModel):
    url: str
    platform: str = "zoom"
    title: str = "Untitled Meeting"


class ChatRequest(BaseModel):
    message: str
    system_prompt: str = ""
    context: dict | None = None

# In-memory store for active meetings
_active_meetings: dict[str, MeetingState] = {}


def _restore_meeting(row: dict) -> MeetingState:
    """Restore MeetingState from a persisted row."""
    from datetime import datetime, timezone
    meeting = MeetingState(
        platform=row["platform"],
        meeting_url=row.get("meeting_url", ""),
        title=row["title"],
    )
    meeting.id = row["id"]
    meeting.status = MeetingStatus[row["status"]]
    if row.get("started_at"):
        meeting.started_at = datetime.fromisoformat(row["started_at"])
    return meeting


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    settings = get_settings()
    configure_logging(settings.log_level)
    # Restore active meetings from SQLite
    for row in load_active_meetings():
        _active_meetings[row["id"]] = _restore_meeting(row)
    yield
    # Cleanup
    _active_meetings.clear()


app = FastAPI(
    title="CyberColleague",
    description="AI Meeting Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workflow_router)

# Static files (if any)
# app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Root page with simple UI."""
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/meetings")
async def list_meetings():
    """List all active meetings."""
    meetings = [
        {
            "id": m.id,
            "status": m.status.name.lower(),
            "platform": m.platform,
            "title": m.title,
            "participant_count": len(m.participants),
            "utterance_count": len(m.transcript),
        }
        for m in _active_meetings.values()
    ]
    return {"meetings": meetings}


@app.post("/api/meetings")
async def create_meeting(request: CreateMeetingRequest):
    """Create and join a new meeting."""
    meeting = MeetingState(
        platform=request.platform,
        meeting_url=request.url,
        title=request.title,
    )
    meeting.transition(MeetingStatus.CONNECTING)
    _active_meetings[meeting.id] = meeting

    # TODO: Actually join via meeting plugin
    meeting.transition(MeetingStatus.JOINED)
    from datetime import datetime, timezone
    meeting.started_at = datetime.now(timezone.utc)

    # Persist to SQLite
    save_meeting(meeting.to_dict())

    return {"id": meeting.id, "status": meeting.status.name.lower()}


@app.post("/api/meetings/{meeting_id}/leave")
async def leave_meeting(meeting_id: str):
    """Leave a meeting."""
    if meeting_id not in _active_meetings:
        return {"error": "Meeting not found"}, 404

    meeting = _active_meetings[meeting_id]
    meeting.transition(MeetingStatus.LEAVING)
    from datetime import datetime, timezone
    meeting.ended_at = datetime.now(timezone.utc)
    meeting.transition(MeetingStatus.ENDED)

    # Generate summary
    summary = meeting.get_summary()

    # Persist final state and clean up
    save_meeting(meeting.to_dict())
    delete_meeting(meeting_id)
    del _active_meetings[meeting_id]

    return {"summary": summary}


@app.get("/api/meetings/{meeting_id}/transcript")
async def get_transcript(meeting_id: str):
    """Get meeting transcript."""
    if meeting_id not in _active_meetings:
        return {"error": "Meeting not found"}, 404

    meeting = _active_meetings[meeting_id]
    return {
        "transcript": meeting.transcript,
        "decisions": meeting.decisions,
        "action_items": meeting.action_items,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket for real-time updates."""
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            # Echo back for now
            await websocket.send_json(
                {"type": "echo", "payload": data}
            )
    except WebSocketDisconnect:
        pass


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """Chat with the CyberColleague agent."""
    from cybercolleague.agent.core import CyberColleagueAgent
    agent = CyberColleagueAgent()
    response = await agent.process(
        user_message=request.message,
        system_prompt=request.system_prompt,
        context=request.context,
    )
    return {"response": response}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "active_meetings": len(_active_meetings)}
