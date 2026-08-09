"""Rolling information checklist for compact stage-1 task intake."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from cybercolleague.agent import ChatMessage, ChatModel, default_chat_model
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
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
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
            timestamp = datetime.now(timezone.utc)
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
        """Return 0.0–1.0 fraction of slots that are CONFIRMED."""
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


@dataclass
class ChecklistEngine:
    """LLM-backed checklist builder and rolling intake updater."""

    chat_model: ChatModel = field(default_factory=default_chat_model)
    fallback_slots: bool = True

    def build_checklist(self, goal: str) -> InformationChecklist:
        """Build the initial information checklist for a task goal.

        Starts with a goal slot — slots are discovered dynamically as intake
        segments arrive.  When no goal was typed before intake, the first
        useful speech segment can fill the still-unknown goal slot.
        """
        normalized_goal = goal.strip()
        slots = [
            InfoSlot(
                key="goal",
                description="这项任务最终需要交付什么结果？",
                status=SlotStatus.CONFIRMED if normalized_goal else SlotStatus.UNKNOWN,
                value=normalized_goal,
            )
        ]
        return InformationChecklist(goal=normalized_goal, slots=slots)

    def build_checklist_local(self, goal: str) -> InformationChecklist:
        """Build a useful checklist immediately without model or network access."""
        return self.build_checklist(goal)

    def ingest_part(
        self,
        checklist: InformationChecklist,
        *,
        text: str = "",
        image_bytes_list: list[bytes] | None = None,
    ) -> InformationChecklist:
        """Fill empty checklist slots from one input segment and append its summary."""
        delta = self.compute_delta(
            checklist.to_dict(),
            text=text,
            image_bytes_list=image_bytes_list,
        )
        self.apply_delta(checklist, delta)
        return checklist

    def compute_delta(
        self,
        checklist_snapshot: dict[str, Any],
        *,
        text: str = "",
        image_bytes_list: list[bytes] | None = None,
    ) -> IntakeDelta:
        """Compute checklist changes for one segment without mutating shared state.

        One LLM call does two things at once:
          (1) Fill existing empty slots that this segment definitively answers.
          (2) Discover NEW slots — information gaps this segment reveals as
              necessary for completing the task.
        """
        segment = text.strip()
        existing_slots = checklist_snapshot.get("slots", [])
        slot_summary = [
            {
                "key": s.get("key", ""),
                "description": s.get("description", ""),
                "status": s.get("status", "unknown"),
            }
            for s in existing_slots
        ]
        messages = [
            ChatMessage(
                role="user",
                content=(
                    "You are a sharp research colleague who listens carefully and "
                    "anticipates what information is still needed.\n\n"
                    "Existing checklist (fill these when the segment gives a definite answer):\n"
                    f"{json.dumps(slot_summary, ensure_ascii=False)}\n\n"
                    f"New segment:\n{segment or '[no text]'}\n\n"
                    "Return JSON only:\n"
                    '{"filled":[{"key":"...","value":"..."}],'
                    '"discovered":[{"key":"..." "description":"需要知道...?"}],'
                    '"summary":"一句话总结这段话的关键信息"}\n\n'
                    "Rules:\n"
                    "- Fill a slot ONLY when this segment gives a definite, specific answer.\n"
                    "- Do NOT fill when the user is vague/uncertain (不确定/没定/可能/大概).\n"
                    "- Discover: if this segment mentions a task (写代码/做大作业/跑实验/写论文) "
                    "but leaves obvious gaps (language? framework? deadline? format?), "
                    "add those gaps as discovered slots with a concise Chinese question as "
                    "the description. Only discover slots that are genuinely necessary for "
                    "completing the task — not trivial details.\n"
                    "- Use snake_case keys for discovered slots.\n"
                    "- Limit discovered slots to at most 3 per segment.\n"
                    "- If nothing new is revealed, return empty lists."
                ),
            )
        ]
        for index, image_bytes in enumerate(image_bytes_list or [], start=1):
            messages.append(
                ChatMessage(
                    role="user",
                    content=f"Image {index} for this same segment.",
                    image_bytes=image_bytes,
                )
            )

        reply = self._reply(
            messages,
            system=(
                "You are a proactive research colleague. You listen to intake segments, "
                "fill known information gaps, and anticipate new gaps — all in one pass. "
                "Return valid JSON only."
            ),
        )
        data = _parse_json_block(reply)
        if data:
            raw_filled = data.get("filled", [])
            filled = raw_filled if isinstance(raw_filled, list) else []
            raw_discovered = data.get("discovered", [])
            discovered = raw_discovered if isinstance(raw_discovered, list) else []
            summary = str(data.get("summary", "")).strip()
            return IntakeDelta(filled=filled, discovered=discovered, summary=summary)

        fallback = _fallback_summary(segment, image_count=len(image_bytes_list or []))
        return IntakeDelta(filled=[], discovered=[], summary=fallback)

    def apply_delta(self, checklist: InformationChecklist, delta: IntakeDelta) -> None:
        """Apply a computed intake delta into the checklist."""
        _apply_filled(checklist, delta.filled)
        _apply_discovered(checklist, delta.discovered)
        summary = str(delta.summary).strip()
        if summary:
            checklist.summaries.append(summary)

    def missing_questions(self, checklist: InformationChecklist) -> list[str]:
        """Ask one concise question for each still-empty slot, using only the checklist."""
        missing = checklist.missing()
        if not missing:
            return []
        reply = self._reply(
            [
                ChatMessage(
                    role="user",
                    content=(
                        "Checklist state:\n"
                        f"{json.dumps(_question_state(checklist), ensure_ascii=False)}\n\n"
                        "Ask one concise user-facing question per EMPTY slot only. "
                        'Return JSON only: {"questions":["..."]}.'
                    ),
                )
            ],
            system=(
                "You ask missing-information questions from a compact checklist. "
                "Do not use or request raw history. Return valid JSON only."
            ),
        )
        data = _parse_json_block(reply)
        questions = [
            str(question).strip() for question in data.get("questions", []) if str(question).strip()
        ]
        if questions:
            return questions[: len(missing)]
        return [_fallback_question(slot) for slot in missing]

    def missing_questions_local(self, checklist: InformationChecklist) -> list[str]:
        """Return deterministic fallback questions without making a model call."""
        return [_fallback_question(slot) for slot in checklist.missing()]

    def _reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        try:
            return self.chat_model.reply(messages, system=system).strip()
        except Exception:  # noqa: BLE001 - LLM availability must not break intake.
            return ""


def _slot_status(value: str) -> SlotStatus:
    try:
        return SlotStatus(value)
    except ValueError:
        return SlotStatus.UNKNOWN


def _parse_json_block(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output with markdown/noise tolerance."""
    if not text.strip():
        return {}
    candidates = [text.strip()]
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        candidates.insert(0, fenced.group(1).strip())
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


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


# Words that signal the user has not actually settled this information; a slot
# "filled" with such a value is really still missing and should stay EMPTY.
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


def _is_hedged(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in _HEDGE_MARKERS)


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
        timestamp=datetime.now(timezone.utc),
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
            # Auto-discover: this slot didn't exist, create it now
            slot = InfoSlot(key=key, description=key, status=SlotStatus.UNKNOWN)
            checklist.slots.append(slot)
            slots_by_key[key] = slot
        # Double-check: reject values the user expressed uncertainty about
        if _is_hedged(value):
            slot.status = SlotStatus.PARTIAL
            slot.value = value
            slot.sources.append(source)
            continue
        # Conflict detection: different non-empty value from a different source
        if slot.value and slot.value != value:
            slot.status = SlotStatus.CONFLICTED
            slot.conflicting_sources.append(source)
        else:
            slot.status = SlotStatus.CONFIRMED
            slot.value = value
            slot.sources.append(source)


def _apply_discovered(checklist: InformationChecklist, raw_discovered: Any) -> None:
    """Add newly discovered information gaps as checklist slots.

    Only adds slots whose keys are not already present in the checklist.
    """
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


def _fallback_summary(text: str, *, image_count: int = 0) -> str:
    normalized = " ".join(text.split())
    if normalized:
        if len(normalized) > 240:
            return f"{normalized[:237]}..."
        return normalized
    if image_count:
        return f"Received {image_count} image(s) for this segment."
    return ""


def _fallback_question(slot: InfoSlot) -> str:
    localized = {
        ContextRole.GOAL.value: "你希望我最后交付什么结果？",
        ContextRole.CURRENT_STATE.value: "项目目前已经做到哪一步？",
        ContextRole.CONSTRAINT.value: "有哪些必须遵守的要求、限制或时间节点？",
        ContextRole.PROBLEM.value: "现在最需要解决的问题或阻碍是什么？",
        ContextRole.BACKGROUND.value: "还有哪些背景信息会影响这项工作？",
        ContextRole.REFERENCE.value: "我还需要参考哪些文件、图片、链接或现有项目？",
    }.get(slot.key.strip())
    if localized:
        return localized
    description = slot.description.strip() or slot.key
    if description.endswith(("?", "？")):
        return description
    return f"{description}?"


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", value.strip().lower()).strip("_")
