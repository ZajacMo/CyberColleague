"""Shared brain session for the three-phase CyberColleague loop."""

from __future__ import annotations

from enum import Enum
from typing import Any

from cybercolleague.context import (
    ContextEventActor,
    ContextEventType,
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    IntakeDepth,
)

from .session import WorkflowSession


class BrainPhase(Enum):
    """Work modes inside one long-lived collaborative brain."""

    QUICK_INTAKE = "quick_intake"
    DEEP_RESEARCH = "deep_research"
    EXECUTION = "execution"


class BrainMemoryLayer(Enum):
    """Durable memory categories shared by every phase."""

    WORKING = "working"
    CONTEXT = "context"
    RESEARCH = "research"
    EXECUTION = "execution"
    LONG_TERM = "long_term"


class BrainSession(WorkflowSession):
    """One shared task brain across intake, research, and execution.

    The three phases are not separate prompts or separate agents. They all read
    and write the same work state, context items, and event log. Phase and layer
    markers make the memory easy to filter without fragmenting the session.
    """

    def current_phase(self) -> BrainPhase:
        """Return the active brain phase."""
        value = self.work.known_facts.get("brain_phase", BrainPhase.QUICK_INTAKE.value)
        return BrainPhase(value)

    def set_phase(self, phase: BrainPhase | str) -> BrainPhase:
        """Switch the brain's active work mode without creating a new session."""
        resolved = _resolve_phase(phase)
        previous = self.work.known_facts.get("brain_phase", "")
        self.work.add_fact("brain_phase", resolved.value)
        self.events.record(
            ContextEventType.CHECKPOINT_RECORDED,
            f"Brain phase: {resolved.value}",
            actor=ContextEventActor.SYSTEM,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.MEDIUM,
            payload={
                "brain_phase": resolved.value,
                "previous_brain_phase": previous,
            },
        )
        return resolved

    def remember(
        self,
        content: str,
        *,
        layer: BrainMemoryLayer | str,
        phase: BrainPhase | str | None = None,
        title: str = "",
        role: ContextRole = ContextRole.IMPORTANT_NOTE,
        source: ContextSource = ContextSource.USER_TEXT,
        importance: ContextImportance = ContextImportance.MEDIUM,
        pinned: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> ContextItem:
        """Store memory in the shared brain for all phases to reuse."""
        resolved_phase = _resolve_phase(phase) if phase is not None else self.current_phase()
        resolved_layer = _resolve_layer(layer)
        item_metadata = dict(metadata or {})
        item_metadata.update(
            {
                "brain_phase": resolved_phase.value,
                "memory_layer": resolved_layer.value,
            }
        )
        item = ContextItem(
            source=source,
            role=role,
            title=title,
            content=content,
            importance=importance,
            pinned=pinned,
            depth=IntakeDepth.STUDIED if resolved_layer == BrainMemoryLayer.RESEARCH else IntakeDepth.GLANCED,
            metadata=item_metadata,
        )
        self.context.add_item(item)
        self.events.record(
            ContextEventType.CONTEXT_ITEM_ADDED,
            content,
            actor=ContextEventActor.ASSISTANT,
            source=source,
            importance=importance,
            context_item_ids=[item.id],
            payload={
                "brain_phase": resolved_phase.value,
                "memory_layer": resolved_layer.value,
                "title": title,
                "role": role.value,
                "pinned": pinned,
            },
        )
        return item

    def recall_memory(
        self,
        *,
        phase: BrainPhase | str | None = None,
        layer: BrainMemoryLayer | str | None = None,
    ) -> list[ContextItem]:
        """Return shared brain memory filtered by phase or layer."""
        resolved_phase = _resolve_phase(phase).value if phase is not None else ""
        resolved_layer = _resolve_layer(layer).value if layer is not None else ""
        items = []
        for item in self.context.items:
            if resolved_phase and item.metadata.get("brain_phase") != resolved_phase:
                continue
            if resolved_layer and item.metadata.get("memory_layer") != resolved_layer:
                continue
            items.append(item)
        return items

    def build_brain_handoff(self) -> dict[str, Any]:
        """Build a compact shared-brain package for Cherry or Hermes agents."""
        memory_by_layer = {
            layer.value: [
                _memory_item_to_dict(item)
                for item in self.recall_memory(layer=layer)
            ]
            for layer in BrainMemoryLayer
        }
        return {
            "session_id": self.work.id,
            "goal": self.work.goal,
            "current_phase": self.current_phase().value,
            "task_status": self.work.status.name,
            "known_facts": self.work.known_facts,
            "open_questions": self.work.open_questions,
            "pending_steps": list(self.work.pending_steps),
            "completed_steps": list(self.work.completed_steps),
            "assumptions": list(self.work.assumptions),
            "interrupts_remaining": self.work.interrupts_remaining(),
            "memory_by_layer": memory_by_layer,
            "agent_context": self.build_agent_context(),
        }


def as_brain_session(session: WorkflowSession) -> BrainSession:
    """Return a BrainSession view over an existing workflow session."""
    if isinstance(session, BrainSession):
        return session
    return BrainSession(
        work=session.work,
        context=session.context,
        events=session.events,
        digestion=session.digestion,
    )


def _resolve_phase(phase: BrainPhase | str) -> BrainPhase:
    if isinstance(phase, BrainPhase):
        return phase
    return BrainPhase(phase)


def _resolve_layer(layer: BrainMemoryLayer | str) -> BrainMemoryLayer:
    if isinstance(layer, BrainMemoryLayer):
        return layer
    return BrainMemoryLayer(layer)


def _memory_item_to_dict(item: ContextItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "content": item.content,
        "source": item.source.value,
        "role": item.role.value,
        "importance": item.importance.value,
        "pinned": item.pinned,
        "brain_phase": item.metadata.get("brain_phase", ""),
        "memory_layer": item.metadata.get("memory_layer", ""),
    }
