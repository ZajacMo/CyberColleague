"""Event log for reconstructing collaborative workspace context over time."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from .intake import ContextImportance, ContextSource


class ContextEventActor(Enum):
    """Who or what produced a context event."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ContextEventType(Enum):
    """Types of events that can happen during collaborative work."""

    USER_SAID = "user_said"
    USER_OPENED_RESOURCE = "user_opened_resource"
    USER_MARKED_IMPORTANT = "user_marked_important"
    USER_CORRECTED_ASSISTANT = "user_corrected_assistant"
    ASSISTANT_ASKED = "assistant_asked"
    USER_ANSWERED = "user_answered"
    CONTEXT_ITEM_ADDED = "context_item_added"
    REFERENCE_ADDED = "reference_added"
    GOAL_UPDATED = "goal_updated"
    PLAN_BUILT = "plan_built"
    TOOL_REQUESTED = "tool_requested"
    TOOL_RESULT_RECORDED = "tool_result_recorded"
    VERIFICATION_RECORDED = "verification_recorded"
    REVIEW_RECORDED = "review_recorded"
    DELIVERY_RECORDED = "delivery_recorded"
    CHECKPOINT_RECORDED = "checkpoint_recorded"


class ContextEventStatus(Enum):
    """Processing status for an event."""

    RECORDED = "recorded"
    NEEDS_REVIEW = "needs_review"
    APPLIED = "applied"
    SUPERSEDED = "superseded"
    ERROR = "error"


@dataclass
class ContextEvent:
    """A structured record of something that changed the work context."""

    event_type: ContextEventType
    summary: str
    actor: ContextEventActor = ContextEventActor.USER
    source: ContextSource = ContextSource.UNKNOWN
    importance: ContextImportance = ContextImportance.MEDIUM
    status: ContextEventStatus = ContextEventStatus.RECORDED
    payload: dict[str, Any] = field(default_factory=dict)
    context_item_ids: list[str] = field(default_factory=list)
    resource_uri: str = ""
    tags: list[str] = field(default_factory=list)
    correlation_id: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def mark_applied(self) -> None:
        """Mark the event as applied to session state or context."""
        self.status = ContextEventStatus.APPLIED

    def mark_needs_review(self) -> None:
        """Mark the event as needing user or assistant review."""
        self.status = ContextEventStatus.NEEDS_REVIEW

    def link_context_item(self, item_id: str) -> None:
        """Link this event to a context item."""
        if item_id not in self.context_item_ids:
            self.context_item_ids.append(item_id)

    def to_timeline_line(self) -> str:
        """Format the event as one compact timeline line."""
        source = self.source.value if self.source != ContextSource.UNKNOWN else "context"
        return f"[{self.created_at.isoformat()}] {self.actor.value}/{self.event_type.value}/{source}: {self.summary}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize this event to a JSON-friendly dict."""
        return {
            "id": self.id,
            "event_type": self.event_type.value,
            "summary": self.summary,
            "actor": self.actor.value,
            "source": self.source.value,
            "importance": self.importance.value,
            "status": self.status.value,
            "payload": self.payload,
            "context_item_ids": self.context_item_ids,
            "resource_uri": self.resource_uri,
            "tags": self.tags,
            "correlation_id": self.correlation_id,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextEvent":
        """Restore a context event from a serialized dict."""
        return cls(
            id=data["id"],
            event_type=ContextEventType(data["event_type"]),
            summary=data.get("summary", ""),
            actor=ContextEventActor(data.get("actor", ContextEventActor.USER.value)),
            source=ContextSource(data.get("source", ContextSource.UNKNOWN.value)),
            importance=ContextImportance(data.get("importance", ContextImportance.MEDIUM.value)),
            status=ContextEventStatus(data.get("status", ContextEventStatus.RECORDED.value)),
            payload=data.get("payload", {}),
            context_item_ids=data.get("context_item_ids", []),
            resource_uri=data.get("resource_uri", ""),
            tags=data.get("tags", []),
            correlation_id=data.get("correlation_id", ""),
            created_at=datetime.fromisoformat(data["created_at"]),
        )


@dataclass
class ContextEventLog:
    """Append-only event log for a workflow or workspace context."""

    session_id: str
    events: list[ContextEvent] = field(default_factory=list)

    def add_event(self, event: ContextEvent) -> ContextEvent:
        """Append an already constructed event."""
        self.events.append(event)
        return event

    def record(
        self,
        event_type: ContextEventType,
        summary: str,
        *,
        actor: ContextEventActor = ContextEventActor.USER,
        source: ContextSource = ContextSource.UNKNOWN,
        importance: ContextImportance = ContextImportance.MEDIUM,
        status: ContextEventStatus = ContextEventStatus.RECORDED,
        payload: dict[str, Any] | None = None,
        context_item_ids: list[str] | None = None,
        resource_uri: str = "",
        tags: list[str] | None = None,
        correlation_id: str = "",
    ) -> ContextEvent:
        """Create and append a structured event."""
        event = ContextEvent(
            event_type=event_type,
            summary=summary,
            actor=actor,
            source=source,
            importance=importance,
            status=status,
            payload=payload or {},
            context_item_ids=context_item_ids or [],
            resource_uri=resource_uri,
            tags=tags or [],
            correlation_id=correlation_id,
        )
        return self.add_event(event)

    def record_user_said(
        self,
        summary: str,
        *,
        source: ContextSource = ContextSource.USER_SPEECH,
        importance: ContextImportance = ContextImportance.MEDIUM,
        tags: list[str] | None = None,
    ) -> ContextEvent:
        """Record a meaningful user utterance."""
        return self.record(
            ContextEventType.USER_SAID,
            summary,
            actor=ContextEventActor.USER,
            source=source,
            importance=importance,
            tags=tags,
        )

    def record_resource_opened(
        self,
        title: str,
        *,
        source: ContextSource,
        resource_uri: str = "",
        importance: ContextImportance = ContextImportance.MEDIUM,
        payload: dict[str, Any] | None = None,
    ) -> ContextEvent:
        """Record that the user opened or showed a resource."""
        summary = f"Opened resource: {title}" if title else "Opened resource"
        event_payload = {"title": title}
        if payload:
            event_payload.update(payload)
        return self.record(
            ContextEventType.USER_OPENED_RESOURCE,
            summary,
            actor=ContextEventActor.USER,
            source=source,
            importance=importance,
            resource_uri=resource_uri,
            payload=event_payload,
        )

    def record_assistant_asked(
        self,
        question: str,
        *,
        correlation_id: str = "",
        importance: ContextImportance = ContextImportance.HIGH,
    ) -> ContextEvent:
        """Record a clarifying question asked by the assistant."""
        return self.record(
            ContextEventType.ASSISTANT_ASKED,
            question,
            actor=ContextEventActor.ASSISTANT,
            source=ContextSource.UNKNOWN,
            importance=importance,
            correlation_id=correlation_id,
        )

    def record_user_answered(
        self,
        answer: str,
        *,
        correlation_id: str = "",
        importance: ContextImportance = ContextImportance.HIGH,
    ) -> ContextEvent:
        """Record the user's answer to a prior assistant question."""
        return self.record(
            ContextEventType.USER_ANSWERED,
            answer,
            actor=ContextEventActor.USER,
            source=ContextSource.USER_SPEECH,
            importance=importance,
            correlation_id=correlation_id,
        )

    def get_recent(self, n: int = 10) -> list[ContextEvent]:
        """Return the most recent events."""
        return self.events[-n:]

    def get_by_type(self, event_type: ContextEventType) -> list[ContextEvent]:
        """Return all events with a given type."""
        return [event for event in self.events if event.event_type == event_type]

    def get_by_actor(self, actor: ContextEventActor) -> list[ContextEvent]:
        """Return all events produced by an actor."""
        return [event for event in self.events if event.actor == actor]

    def get_by_context_item(self, item_id: str) -> list[ContextEvent]:
        """Return all events linked to a context item."""
        return [event for event in self.events if item_id in event.context_item_ids]

    def get_by_correlation(self, correlation_id: str) -> list[ContextEvent]:
        """Return all events with the same correlation id."""
        return [
            event for event in self.events
            if event.correlation_id and event.correlation_id == correlation_id
        ]

    def to_prompt_timeline(self, max_events: int = 10) -> str:
        """Build a concise timeline section for an agent prompt."""
        recent = self.get_recent(max_events)
        if not recent:
            return "Recent workspace events: none"
        lines = ["Recent workspace events:"]
        lines.extend(f"- {event.to_timeline_line()}" for event in recent)
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the event log to a JSON-friendly dict."""
        return {
            "session_id": self.session_id,
            "events": [event.to_dict() for event in self.events],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContextEventLog":
        """Restore an event log from a serialized dict."""
        return cls(
            session_id=data["session_id"],
            events=[
                ContextEvent.from_dict(event)
                for event in data.get("events", [])
            ],
        )
