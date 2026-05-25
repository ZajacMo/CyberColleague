"""FastAPI web application for meeting management."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from cybercolleague.config import get_settings
from cybercolleague.logging_config import configure_logging
from cybercolleague.meeting.state import MeetingState, MeetingStatus

# In-memory store for active meetings
_active_meetings: dict[str, MeetingState] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    settings = get_settings()
    configure_logging(settings.log_level)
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
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files (if any)
# app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    """Root page with simple UI."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>CyberColleague</title>
        <style>
            body { font-family: system-ui, sans-serif; max-width: 900px; margin: 40px auto; padding: 20px; }
            h1 { color: #333; }
            .card { border: 1px solid #ddd; border-radius: 8px; padding: 20px; margin: 10px 0; }
            .status { padding: 4px 12px; border-radius: 4px; font-size: 12px; font-weight: bold; }
            .status-idle { background: #eee; color: #666; }
            .status-active { background: #d4edda; color: #155724; }
            .status-error { background: #f8d7da; color: #721c24; }
            button { padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; margin: 5px; }
            .btn-primary { background: #007bff; color: white; }
            .btn-danger { background: #dc3545; color: white; }
            .btn-secondary { background: #6c757d; color: white; }
            input, select { padding: 8px; margin: 5px; border: 1px solid #ddd; border-radius: 4px; }
            #log { background: #1e1e1e; color: #d4d4d4; padding: 15px; border-radius: 4px; 
                   font-family: monospace; height: 300px; overflow-y: auto; white-space: pre-wrap; }
        </style>
    </head>
    <body>
        <h1>🤖 CyberColleague</h1>
        <p>AI Meeting Assistant - Joins meetings, listens, understands, and acts</p>
        
        <div class="card">
            <h3>Join Meeting</h3>
            <input type="text" id="meetingUrl" placeholder="Meeting URL (Zoom/Teams/Meet)" size="50">
            <select id="platform">
                <option value="zoom">Zoom</option>
                <option value="teams">Teams</option>
                <option value="meet">Google Meet</option>
            </select>
            <button class="btn-primary" onclick="joinMeeting()">Join</button>
        </div>
        
        <div class="card">
            <h3>Active Meetings</h3>
            <div id="meetings">No active meetings</div>
        </div>
        
        <div class="card">
            <h3>Live Log</h3>
            <div id="log">Ready...</div>
        </div>
        
        <script>
            const ws = new WebSocket(`ws://${window.location.host}/ws`);
            const logEl = document.getElementById('log');
            
            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                logEl.textContent += `\\n[${new Date().toLocaleTimeString()}] ${data.type}: ${JSON.stringify(data.payload)}`;
                logEl.scrollTop = logEl.scrollHeight;
                if (data.type === 'meeting_list') updateMeetings(data.payload);
            };
            
            async function joinMeeting() {
                const url = document.getElementById('meetingUrl').value;
                const platform = document.getElementById('platform').value;
                if (!url) return alert('Please enter a meeting URL');
                
                const res = await fetch('/api/meetings', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({url, platform})
                });
                const data = await res.json();
                log(`Joined meeting: ${data.id}`);
            }
            
            async function leaveMeeting(id) {
                await fetch(`/api/meetings/${id}/leave`, {method: 'POST'});
                log(`Left meeting: ${id}`);
            }
            
            function updateMeetings(meetings) {
                const el = document.getElementById('meetings');
                if (!meetings.length) { el.innerHTML = 'No active meetings'; return; }
                el.innerHTML = meetings.map(m => `
                    <div style="display:flex;align-items:center;gap:10px;margin:5px 0;">
                        <span class="status status-${m.status.toLowerCase()}">${m.status}</span>
                        <span>${m.platform} - ${m.title || m.id}</span>
                        <button class="btn-danger" onclick="leaveMeeting('${m.id}')">Leave</button>
                    </div>
                `).join('');
            }
            
            function log(msg) {
                logEl.textContent += `\\n[${new Date().toLocaleTimeString()}] ${msg}`;
                logEl.scrollTop = logEl.scrollHeight;
            }
            
            // Poll for meetings
            setInterval(async () => {
                const res = await fetch('/api/meetings');
                const data = await res.json();
                updateMeetings(data.meetings);
            }, 2000);
        </script>
    </body>
    </html>
    """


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
async def create_meeting(request: dict):
    """Create and join a new meeting."""
    meeting = MeetingState(
        platform=request.get("platform", "zoom"),
        meeting_url=request.get("url", ""),
        title=request.get("title", "Untitled Meeting"),
    )
    meeting.transition(MeetingStatus.CONNECTING)
    _active_meetings[meeting.id] = meeting

    # TODO: Actually join via meeting plugin
    meeting.transition(MeetingStatus.JOINED)
    from datetime import datetime, timezone
    meeting.started_at = datetime.now(timezone.utc)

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

    # Clean up after a delay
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
async def chat(request: dict):
    """Simple chat endpoint (placeholder without Hermes)."""
    message = request.get("message", "")
    return {"response": f"Echo: {message}"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "active_meetings": len(_active_meetings)}
