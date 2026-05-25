"""Meeting state machine."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Any


class MeetingStatus(Enum):
    """Meeting lifecycle states."""

    IDLE = auto()
    CONNECTING = auto()
    JOINED = auto()
    LISTENING = auto()
    SPEAKING = auto()
    LEAVING = auto()
    ENDED = auto()
    ERROR = auto()


@dataclass
class Participant:
    """A meeting participant."""

    id: str
    name: str
    role: str = "attendee"  # host, cohost, attendee
    is_speaking: bool = False
    joined_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class MeetingState:
    """Complete state of an ongoing or completed meeting."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    status: MeetingStatus = MeetingStatus.IDLE
    platform: str = ""  # zoom, teams, meet
    meeting_url: str = ""
    title: str = ""
    started_at: datetime | None = None
    ended_at: datetime | None = None

    # Participants
    participants: dict[str, Participant] = field(default_factory=dict)
    self_participant: Participant | None = None

    # Content
    transcript: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    action_items: list[dict[str, Any]] = field(default_factory=list)
    agenda: list[str] = field(default_factory=list)

    # Metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    def transition(self, new_status: MeetingStatus) -> None:
        """Transition to a new state with validation."""
        valid_transitions = {
            MeetingStatus.IDLE: [MeetingStatus.CONNECTING],
            MeetingStatus.CONNECTING: [MeetingStatus.JOINED, MeetingStatus.ERROR],
            MeetingStatus.JOINED: [MeetingStatus.LISTENING, MeetingStatus.LEAVING, MeetingStatus.ERROR],
            MeetingStatus.LISTENING: [MeetingStatus.SPEAKING, MeetingStatus.LEAVING, MeetingStatus.ERROR],
            MeetingStatus.SPEAKING: [MeetingStatus.LISTENING, MeetingStatus.LEAVING, MeetingStatus.ERROR],
            MeetingStatus.LEAVING: [MeetingStatus.ENDED, MeetingStatus.ERROR],
            MeetingStatus.ENDED: [MeetingStatus.IDLE],
            MeetingStatus.ERROR: [MeetingStatus.IDLE, MeetingStatus.CONNECTING],
        }
        allowed = valid_transitions.get(self.status, [])
        if new_status not in allowed and self.status != MeetingStatus.ERROR:
            raise ValueError(
                f"Invalid transition from {self.status.name} to {new_status.name}"
            )
        self.status = new_status

    def add_utterance(self, speaker: str, text: str, timestamp: datetime | None = None) -> dict[str, Any]:
        """Add a transcript utterance."""
        entry = {
            "id": str(uuid.uuid4())[:8],
            "speaker": speaker,
            "text": text,
            "timestamp": timestamp or datetime.now(timezone.utc),
        }
        self.transcript.append(entry)
        return entry

    def add_decision(self, text: str) -> None:
        """Record a decision made in the meeting."""
        self.decisions.append(text)

    def add_action_item(self, text: str, assignee: str = "", due: str = "") -> dict[str, Any]:
        """Add an action item extracted from the meeting."""
        item = {
            "id": str(uuid.uuid4())[:8],
            "text": text,
            "assignee": assignee,
            "due": due,
            "status": "pending",
            "created_at": datetime.now(timezone.utc),
        }
        self.action_items.append(item)
        return item

    def get_summary(self) -> dict[str, Any]:
        """Generate a meeting summary."""
        duration = None
        if self.started_at and self.ended_at:
            duration = (self.ended_at - self.started_at).total_seconds()

        return {
            "id": self.id,
            "title": self.title,
            "platform": self.platform,
            "status": self.status.name,
            "duration_seconds": duration,
            "participant_count": len(self.participants),
            "utterance_count": len(self.transcript),
            "decisions": self.decisions,
            "action_items": self.action_items,
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dict."""
        return {
            "id": self.id,
            "status": self.status.name,
            "platform": self.platform,
            "title": self.title,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "participants": [
                {"id": p.id, "name": p.name, "role": p.role}
                for p in self.participants.values()
            ],
            "transcript": self.transcript,
            "decisions": self.decisions,
            "action_items": self.action_items,
        }
