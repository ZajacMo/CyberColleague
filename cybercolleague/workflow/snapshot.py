"""Snapshot helpers for exporting workflow state to persistence or UI layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from cybercolleague.context import ContextEventLog, WorkspaceContext

from .digestion import DigestionQueue
from .engine import WorkflowTurn
from .session import WorkflowSession
from .state import WorkSession


@dataclass
class WorkflowSnapshot:
    """Serializable view of a workflow session and optional current turn."""

    session: WorkflowSession
    turn: WorkflowTurn | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        """Serialize the workflow snapshot to a JSON-friendly dict."""
        data = {
            "created_at": self.created_at.isoformat(),
            "work": self.session.work.to_dict(),
            "context": self.session.context.to_dict(),
            "events": self.session.events.to_dict(),
            "digestion": self.session.digestion.to_dict(),
            "agent_context": self.session.build_agent_context(),
        }
        if self.turn is not None:
            data["turn"] = self.turn.to_dict()
        else:
            data["turn"] = None
        return data


def build_workflow_snapshot(
    session: WorkflowSession,
    turn: WorkflowTurn | None = None,
) -> WorkflowSnapshot:
    """Build a snapshot for the current workflow session."""
    return WorkflowSnapshot(session=session, turn=turn)


def restore_workflow_session(data: dict[str, Any]) -> WorkflowSession:
    """Restore a workflow session from snapshot data."""
    session = WorkflowSession(
        work=WorkSession.from_dict(data["work"]),
        context=WorkspaceContext.from_dict(data["context"]),
        events=ContextEventLog.from_dict(data["events"]),
    )
    if "digestion" in data:
        session.digestion = DigestionQueue.from_dict(data["digestion"])
    return session
