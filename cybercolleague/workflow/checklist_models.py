"""Data models and deterministic slot-mutation helpers for task intake checklists."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from cybercolleague.context import ContextRole


class SlotStatus(Enum):
    """How confidently a checklist slot has been filled.

    ``EMPTY`` and ``FILLED`` are kept for backward compatibility with older
    serialized sessions.  New code should prefer ``UNKNOWN`` and ``CONFIRMED``.
    """

    EMPTY = "empty"  # legacy alias for UNKNOWN
    FILLED = "filled"  # legacy alias for CONFIRMED
    UNKNOWN = "unknown"  # no information at all
    PARTIAL = "partial"  # some information, but missing key details
    CONFIRMED = "confirmed"  # definite, sourced information
    CONFLICTED = "conflicted"  # multiple sources disagree


@dataclass
class SlotSource:
    """Attribution for where a checklist slot value came from."""

    text: str  # e.g. "老师要求第3页", "user said at 02:14"
    source_type: str = "user_speech"  # "user_speech", "document", "screen", "web"
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-friendly data."""
        return {
            "text": self.text,
            "source_type": self.source_type,
            "timestamp": self.timestamp.isoformat(),
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SlotSource:
        """Restore from JSON-friendly data."""
        ts_str = str(data.get("timestamp", ""))
        try:
            timestamp = datetime.fromisoformat(ts_str)
        except (ValueError, TypeError):
            timestamp = datetime.now(UTC)
        return cls(
            text=str(data.get("text", "")).strip(),
            source_type=str(data.get("source_type", "user_speech")).strip(),
            timestamp=timestamp,
            confidence=float(data.get("confidence", 1.0)),
        )


@dataclass
class InfoSlot:
    """One required piece of information for a task."""

    key: str
    description: str
    status: SlotStatus = SlotStatus.UNKNOWN
    value: str = ""
    sources: list[SlotSource] = field(default_factory=list)
    conflicting_sources: list[SlotSource] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        """True when the slot has no usable information."""
        return self.status in {SlotStatus.EMPTY, SlotStatus.UNKNOWN}

    @property
    def is_confirmed(self) -> bool:
        """True when the slot carries definite, sourced information."""
        return self.status in {SlotStatus.CONFIRMED, SlotStatus.FILLED}

    def to_dict(self) -> dict[str, Any]:
        """Serialize the slot to JSON-friendly data."""
        return {
            "key": self.key,
            "description": self.description,
            "status": self.status.value,
            "value": self.value,
            "sources": [s.to_dict() for s in self.sources],
            "conflicting_sources": [s.to_dict() for s in self.conflicting_sources],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InfoSlot:
        """Restore a slot from JSON-friendly data."""
        status = _slot_status(str(data.get("status", SlotStatus.UNKNOWN.value)))
        slot = cls(
            key=str(data.get("key", "")).strip(),
            description=str(data.get("description", "")).strip(),
            status=status,
            value=str(data.get("value", "")).strip(),
        )
        slot.sources = [
            SlotSource.from_dict(s) for s in data.get("sources", []) if isinstance(s, dict)
        ]
        slot.conflicting_sources = [
            SlotSource.from_dict(s)
            for s in data.get("conflicting_sources", [])
            if isinstance(s, dict)
        ]
        return slot


@dataclass
class InformationChecklist:
    """A task's required information, filled incrementally during intake."""

    goal: str = ""
    slots: list[InfoSlot] = field(default_factory=list)
    summaries: list[str] = field(default_factory=list)

    def filled(self) -> list[InfoSlot]:
        """Return slots that are CONFIRMED or FILLED."""
        return [
            slot for slot in self.slots if slot.status in {SlotStatus.FILLED, SlotStatus.CONFIRMED}
        ]

    def missing(self) -> list[InfoSlot]:
        """Return slots that still need user-provided information."""
        return [
            slot
            for slot in self.slots
            if slot.status not in {SlotStatus.FILLED, SlotStatus.CONFIRMED}
        ]

    def partial(self) -> list[InfoSlot]:
        """Return slots that have some information but lack key details."""
        return [slot for slot in self.slots if slot.status == SlotStatus.PARTIAL]

    def conflicted(self) -> list[InfoSlot]:
        """Return slots where multiple sources disagree."""
        return [slot for slot in self.slots if slot.status == SlotStatus.CONFLICTED]

    def completion_ratio(self) -> float:
        """Return 0.0-1.0 fraction of slots that are CONFIRMED."""
        if not self.slots:
            return 0.0
        return len(self.filled()) / len(self.slots)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the checklist to JSON-friendly data."""
        return {
            "goal": self.goal,
            "slots": [slot.to_dict() for slot in self.slots],
            "summaries": list(self.summaries),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InformationChecklist:
        """Restore a checklist from JSON-friendly data."""
        slots = [
            InfoSlot.from_dict(slot) for slot in data.get("slots", []) if isinstance(slot, dict)
        ]
        summaries = [
            str(summary).strip() for summary in data.get("summaries", []) if str(summary).strip()
        ]
        return cls(goal=str(data.get("goal", "")).strip(), slots=slots, summaries=summaries)


@dataclass
class IntakeDelta:
    """One intake segment's proposed checklist updates and summary."""

    filled: list[dict[str, Any]]
    summary: str
    discovered: list[dict[str, Any]] = field(default_factory=list)
    understood: bool = True


@dataclass
class IntakeReadinessAssessment:
    """Whether live intake contains enough information to start useful work."""

    ready: bool
    confidence: float
    blocking_questions: list[str] = field(default_factory=list)
    inferred_goal: str = ""


# Words that signal the user has not actually settled this information; a slot
# "filled" with such a value is really still PARTIAL and should remain askable.
_HEDGE_MARKERS = (
    "不确定",
    "没想好",
    "没定",
    "还没",
    "待定",
    "不知道",
    "再看看",
    "可能",
    "大概",
    "也许",
    "tbd",
    "unsure",
    "not sure",
    "undecided",
    "unknown",
)

_ACCUMULATING_SLOT_KEYS = {"background", "reference"}
_NORMALIZE_KEY_RE = re.compile(r"[^a-z0-9_]+")


def _slot_status(value: str) -> SlotStatus:
    try:
        return SlotStatus(value)
    except ValueError:
        return SlotStatus.UNKNOWN


def _normalize_key(value: str) -> str:
    return _NORMALIZE_KEY_RE.sub("_", value.strip().lower()).strip("_")


def _is_hedged(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in _HEDGE_MARKERS)


def _slots_from_json(data: dict[str, Any]) -> list[InfoSlot]:
    slots: list[InfoSlot] = []
    raw_slots = data.get("slots", [])
    if not isinstance(raw_slots, list):
        return slots
    seen: set[str] = set()
    for raw_slot in raw_slots:
        if not isinstance(raw_slot, dict):
            continue
        key = _normalize_key(str(raw_slot.get("key", "")))
        description = str(raw_slot.get("description", "")).strip()
        if not key or not description or key in seen:
            continue
        seen.add(key)
        slots.append(InfoSlot(key=key, description=description))
    return slots


def _fallback_slots() -> list[InfoSlot]:
    descriptions = {
        ContextRole.GOAL: "这项任务最终需要交付什么结果？",
        ContextRole.CURRENT_STATE: "项目目前做到什么程度，需要从哪里开始？",
        ContextRole.CONSTRAINT: "有哪些要求、限制、截止时间或预算边界？",
        ContextRole.PROBLEM: "当前最需要解决的问题或阻碍是什么？",
        ContextRole.BACKGROUND: "有哪些背景信息会影响这项工作？",
        ContextRole.REFERENCE: "需要参考哪些文件、图片、链接或已有项目？",
    }
    return [
        InfoSlot(key=role.value, description=description, status=SlotStatus.UNKNOWN)
        for role, description in descriptions.items()
    ]


def _apply_filled(
    checklist: InformationChecklist,
    raw_filled: Any,
    *,
    source_text: str = "",
    source_type: str = "user_speech",
) -> None:
    """Apply filled values with source tracking and conflict detection."""
    if not isinstance(raw_filled, list):
        return
    slots_by_key = {slot.key: slot for slot in checklist.slots}
    source = SlotSource(
        text=source_text or "intake segment",
        source_type=source_type,
        timestamp=datetime.now(UTC),
        confidence=1.0,
    )
    for item in raw_filled:
        if not isinstance(item, dict):
            continue
        key = _normalize_key(str(item.get("key", "")))
        value = str(item.get("value", "")).strip()
        if not value:
            continue
        slot = slots_by_key.get(key)
        if slot is None:
            description = {"output_format": "最终交付格式"}.get(key, key)
            slot = InfoSlot(key=key, description=description, status=SlotStatus.UNKNOWN)
            checklist.slots.append(slot)
            slots_by_key[key] = slot
        if _is_hedged(value):
            slot.status = SlotStatus.PARTIAL
            slot.value = value
            slot.sources.append(source)
            continue
        if slot.status is SlotStatus.PARTIAL:
            slot.status = SlotStatus.CONFIRMED
            slot.value = value
            slot.sources.append(source)
            slot.conflicting_sources.clear()
            continue
        if slot.key in _ACCUMULATING_SLOT_KEYS and slot.value:
            existing_values = [part.strip() for part in slot.value.split("\n") if part.strip()]
            if value not in existing_values:
                existing_values.append(value)
            slot.status = SlotStatus.CONFIRMED
            slot.value = "\n".join(existing_values[-20:])
            slot.sources.append(source)
            continue
        if slot.value and slot.value != value:
            slot.status = SlotStatus.CONFLICTED
            slot.conflicting_sources.append(source)
        else:
            slot.status = SlotStatus.CONFIRMED
            slot.value = value
            slot.sources.append(source)


def _apply_discovered(checklist: InformationChecklist, raw_discovered: Any) -> None:
    """Add newly discovered information gaps as checklist slots."""
    if not isinstance(raw_discovered, list):
        return
    existing_keys = {slot.key for slot in checklist.slots}
    for item in raw_discovered:
        if not isinstance(item, dict):
            continue
        key = _normalize_key(str(item.get("key", "")))
        description = str(item.get("description", "")).strip()
        if not key or not description or key in existing_keys:
            continue
        existing_keys.add(key)
        checklist.slots.append(
            InfoSlot(key=key, description=description, status=SlotStatus.UNKNOWN)
        )


def _question_state(checklist: InformationChecklist) -> dict[str, Any]:
    return {
        "goal": checklist.goal,
        "slots": [slot.to_dict() for slot in checklist.slots],
    }
