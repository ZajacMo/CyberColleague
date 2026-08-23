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
    understood: bool = True


@dataclass
class IntakeReadinessAssessment:
    """Whether live intake contains enough information to start useful work."""

    ready: bool
    confidence: float
    blocking_questions: list[str] = field(default_factory=list)
    inferred_goal: str = ""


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
                    '"discovered":[{"key":"...","description":"需要确认...？"}],'
                    '"summary":"一句话总结这段话的关键信息"}\n\n'
                    "Rules:\n"
                    "- Fill a slot ONLY when this segment gives a definite, specific answer.\n"
                    "- Do NOT fill when the user is vague/uncertain (不确定/没定/可能/大概).\n"
                    "- Discover only a gap that could genuinely BLOCK starting useful work. "
                    "Do not create slots for optional preferences such as framework, format, "
                    "deadline, background, or references when a competent colleague can use "
                    "reasonable defaults and revise later.\n"
                    "- A simple, reversible request with a clear output usually needs no new gap.\n"
                    "- Write every description in the user's language. If the segment contains "
                    "Chinese, the description must be Chinese.\n"
                    "- Use snake_case keys for discovered slots.\n"
                    "- Limit discovered slots to at most 1 per segment.\n"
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
        deterministic_filled = _explicit_facts_from_segment(segment)
        if data:
            raw_filled = data.get("filled", [])
            filled = raw_filled if isinstance(raw_filled, list) else []
            filled = _merge_filled_facts(filled, deterministic_filled)
            raw_discovered = data.get("discovered", [])
            discovered = raw_discovered if isinstance(raw_discovered, list) else []
            summary = str(data.get("summary", "")).strip()
            return IntakeDelta(
                filled=filled,
                discovered=discovered,
                summary=summary,
                understood=True,
            )

        fallback = _fallback_summary(segment, image_count=len(image_bytes_list or []))
        return IntakeDelta(
            filled=deterministic_filled,
            discovered=[],
            summary=fallback,
            understood=False,
        )

    def apply_delta(self, checklist: InformationChecklist, delta: IntakeDelta) -> None:
        """Apply a computed intake delta into the checklist."""
        _apply_filled(checklist, delta.filled)
        _apply_discovered(checklist, delta.discovered)
        goal_slot = next((slot for slot in checklist.slots if slot.key == "goal"), None)
        if goal_slot is not None and goal_slot.is_confirmed and goal_slot.value.strip():
            checklist.goal = goal_slot.value.strip()
        summary = str(delta.summary).strip()
        if summary:
            checklist.summaries.append(summary)

    def assess_execution_readiness(
        self,
        checklist: InformationChecklist,
        *,
        transcript: str,
    ) -> IntakeReadinessAssessment:
        """Select only gaps that truly prevent useful, safe work from starting.

        The rolling checklist intentionally records more possibilities than should
        ever be shown to a user.  This final pass separates optional information
        that a colleague can infer from genuine blockers that require interruption.
        """
        normalized_transcript = transcript.strip()
        if not normalized_transcript:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=["你希望我完成什么任务？"],
            )

        # Explicitly unresolved user decisions are real gaps even when the
        # requested artifact itself is concrete.  This gate must run before the
        # low-risk shortcut below; otherwise a sentence such as “做一个 Word
        # 报告，但 A/B 方案必须由我确认” would incorrectly start immediately.
        explicit_questions = _explicit_blocking_questions(normalized_transcript)
        if explicit_questions:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=explicit_questions[:1],
                inferred_goal=checklist.goal.strip()
                or " ".join(normalized_transcript.split())[:240],
            )

        # A concrete artifact does not make contradictory instructions safe to
        # execute.  Detect the conflict before the reversible-task shortcut so
        # the colleague asks about the actual competing requirements instead
        # of falling back to a generic deliverable question.
        conflict_question = _requirement_conflict_question(normalized_transcript)
        if conflict_question:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=[conflict_question],
                inferred_goal=_inferred_task_goal(checklist, normalized_transcript),
            )

        # Track deterministic, task-specific gaps as a guardrail, but still let
        # the model phrase a richer contextual question when it is available.
        # The guardrail replaces generic questionnaire output and protects the
        # same behavior when the provider is rate-limited or offline.
        contextual_blocker = _contextual_start_blocker(normalized_transcript)

        # A concrete, low-risk deliverable should start immediately even if a
        # model tries to turn the generic checklist back into a questionnaire.
        # General intent such as "I want to do a course project" is not enough:
        # the model still needs to decide whether a real blocker remains.
        if (
            (
                _looks_like_concrete_deliverable(normalized_transcript)
                or _looks_like_executable_experiment(normalized_transcript)
            )
            and not _has_consequential_intent(normalized_transcript)
            and not contextual_blocker
        ):
            return IntakeReadinessAssessment(
                ready=True,
                confidence=0.97,
                inferred_goal=_inferred_task_goal(checklist, normalized_transcript),
            )

        state = {
            "goal": checklist.goal,
            "slots": [slot.to_dict() for slot in checklist.slots],
        }
        reply = self._reply(
            [
                ChatMessage(
                    role="user",
                    content=(
                        "Evaluate whether a capable colleague can START useful work from this "
                        "intake without interrupting the user.\n\n"
                        f"Complete intake transcript:\n{normalized_transcript}\n\n"
                        "Internal checklist candidates (these are hints, not mandatory fields):\n"
                        f"{json.dumps(state, ensure_ascii=False)}\n\n"
                        "Return JSON only:\n"
                        '{"ready":true,"confidence":0.98,"inferred_goal":"...",'
                        '"blocking_gaps":[{"question":"...",'
                        '"evidence":"用户原话中的短引用",'
                        '"missing_decision":"缺少的唯一决定",'
                        '"why_blocking":"不回答就无法安全开始的原因"}]}\n\n'
                        "Rules:\n"
                        "- Missing optional preferences, current state, background, deadline, "
                        "framework, format, or references do NOT block a simple reversible task.\n"
                        "- Use reasonable defaults and revise later whenever that is safe.\n"
                        "- Ask only when the requested output is genuinely ambiguous, two facts "
                        "conflict, or guessing could spend money, publish/send externally, delete "
                        "data, expose secrets, or make useful work impossible.\n"
                        "- A clear request for a small demo, example, draft, analysis, or local "
                        "prototype should normally be ready with zero questions.\n"
                        "- Confidence measures ability to begin useful work, not knowledge of every "
                        "eventual detail. Ready work must have confidence >= 0.95.\n"
                        "- Ask exactly 0 or 1 blocking question. Have a natural follow-up turn "
                        "instead of presenting a questionnaire. The question must use the same "
                        "language as the user; Chinese intake must produce Chinese questions."
                        "\n- Never ask the user to choose from a generic deliverable menu. "
                        "Every question must name the concrete object, artifact, decision, or "
                        "risk found in this transcript, and must not re-ask a fact already spoken."
                        "\n- For every blocker, quote the exact user evidence that exposed it. If you "
                        "cannot cite evidence or name one missing decision, return no blocker."
                    ),
                )
            ],
            system=(
                "You are an autonomous senior colleague. Avoid questionnaire behavior. "
                "Do not treat a generic checklist as a form that must be completed. "
                "Return valid JSON only."
            ),
        )
        data = _parse_json_block(reply)
        if not data:
            return _fallback_readiness(checklist, normalized_transcript)

        raw_questions = _raw_readiness_questions(data, transcript=normalized_transcript)
        questions = _normalize_blocking_questions(
            raw_questions,
            transcript=normalized_transcript,
        )
        if contextual_blocker:
            # The deterministic blocker represents a fact without which the
            # requested object cannot be produced at all.  Do not let a model
            # replace it with a merely optional preference such as location,
            # deadline, style, or framework. A richer model question is kept
            # only when it demonstrably asks for the same missing fact.
            grounded = [
                question
                for question in questions
                if _question_addresses_contextual_gap(
                    question,
                    blocker=contextual_blocker,
                    transcript=normalized_transcript,
                )
            ]
            questions = grounded[:1] or [contextual_blocker]
        consequential_context = "\n".join(
            part for part in (checklist.goal.strip(), normalized_transcript) if part
        )
        if (
            _has_consequential_intent(consequential_context)
            and not _consequential_authorization_is_explicit(consequential_context)
            and not questions
        ):
            # Cost, external publication, deletion, and production changes
            # always require an explicit user checkpoint.  This deterministic
            # gate remains in force even if a model incorrectly returns ready.
            questions = [_consequential_confirmation_question(consequential_context)]
        try:
            confidence = min(1.0, max(0.0, float(data.get("confidence", 0.0))))
        except (TypeError, ValueError):
            confidence = 0.0
        inferred_goal = str(data.get("inferred_goal", "")).strip()

        # Never keep the user waiting for an invisible reason.  If the model
        # found no concrete blocker, the task is ready and reasonable defaults
        # count toward the requested 95% start confidence.
        ready = not questions
        if ready:
            confidence = max(confidence, 0.95)
            # The complete spoken intake is authoritative. A rolling goal may
            # have been confirmed before the user answered the first-round
            # question, so do not hand an older partial goal to execution.
            inferred_goal = _inferred_task_goal(checklist, normalized_transcript)
        return IntakeReadinessAssessment(
            ready=ready,
            confidence=confidence,
            blocking_questions=questions,
            inferred_goal=inferred_goal,
        )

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

_ACCUMULATING_SLOT_KEYS = {"background", "reference"}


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
            description = {
                "output_format": "最终交付格式",
            }.get(key, key)
            slot = InfoSlot(key=key, description=description, status=SlotStatus.UNKNOWN)
            checklist.slots.append(slot)
            slots_by_key[key] = slot
        # Double-check: reject values the user expressed uncertainty about
        if _is_hedged(value):
            slot.status = SlotStatus.PARTIAL
            slot.value = value
            slot.sources.append(source)
            continue
        # A later definite user answer fills an earlier explicitly uncertain
        # value.  Treating "还没决定" -> "就用 CIFAR10" as a conflict left a
        # stale hole open and made the first-round colleague ask for facts the
        # user had already supplied.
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


def _fallback_readiness(
    checklist: InformationChecklist,
    transcript: str,
) -> IntakeReadinessAssessment:
    """Degrade safely without reviving the old six-field questionnaire."""
    known_goal = checklist.goal.strip() or next(
        (
            slot.value.strip()
            for slot in checklist.slots
            if slot.key == "goal" and slot.is_confirmed and slot.value.strip()
        ),
        "",
    )
    consequential_context = "\n".join(part for part in (known_goal, transcript) if part)
    explicit_questions = _explicit_blocking_questions(transcript)
    if explicit_questions:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=explicit_questions[:1],
            inferred_goal=known_goal or " ".join(transcript.split())[:240],
        )
    conflict_question = _requirement_conflict_question(transcript)
    if conflict_question:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[conflict_question],
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    if _has_consequential_intent(
        consequential_context
    ) and not _consequential_authorization_is_explicit(consequential_context):
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[_consequential_confirmation_question(transcript)],
            inferred_goal=known_goal or " ".join(transcript.split())[:240],
        )
    contextual_blocker = _contextual_start_blocker(transcript)
    if contextual_blocker:
        return IntakeReadinessAssessment(
            ready=False,
            confidence=0.0,
            blocking_questions=[contextual_blocker],
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    if _looks_like_concrete_deliverable(transcript) or _looks_like_executable_experiment(
        transcript
    ):
        return IntakeReadinessAssessment(
            ready=True,
            confidence=0.95,
            inferred_goal=_inferred_task_goal(checklist, transcript),
        )
    return IntakeReadinessAssessment(
        ready=False,
        confidence=0.0,
        blocking_questions=[_contextual_unknown_blocker(transcript)],
        inferred_goal=_inferred_task_goal(checklist, transcript),
    )


def _inferred_task_goal(checklist: InformationChecklist, transcript: str) -> str:
    """Prefer the user's actionable request over greetings and intake chatter."""
    actionable = _actionable_task_text(transcript)
    if actionable:
        return actionable[:240]
    known_goal = _actionable_task_text(checklist.goal)
    return known_goal[:240]


def _actionable_task_text(text: str) -> str:
    """Remove utterances that only manage the conversation, not the task."""
    clauses = [
        clause.strip(" \t\n，。！？!?；;")
        # STT commonly emits an ASCII full stop after an English greeting
        # (``Hallo.``) and Chinese punctuation for the task that follows.  If
        # the ASCII stop is not a boundary, the greeting and assignment become
        # one clause and the greeting is later mistaken for artifact content.
        # Keep decimal points intact while accepting both punctuation systems.
        for clause in re.split(r"[\n。！？!?；;]+|\.(?=[\s\u3400-\u9fff]|$)", text)
        if clause.strip(" \t\n，。！？!?；;")
    ]
    meta_patterns = (
        r"(?:(?:hi|hello|hallo|hey)\b|你好|您好|喂)",
        r"(?:你|您)?(?:能|可以)?听(?:到|见|懂)?我(?:说话)?(?:吗|吧)?",
        r"请听我说话(?:吧)?",
        r"(?:你|您)?(?:要)?请(?:先)?理解我(?:现在)?说的?(?:这些)?话(?:吧)?",
        r"(?:我)?(?:现在)?开始(?:说|讲)(?:了|吧)?",
        r"(?:你|您)(?:在|还在)听(?:吗|吧)?",
        r"(?:先)?别回答(?:我)?",
        r"我接下来(?:说|讲)(?:一下)?",
        # Assignment framing describes the conversation, not the requested
        # artifact.  Real speech often arrives as separate chunks such as
        # “我现在派给你一个任务” and “派给你一个任务就是输出 Word”.
        r"(?:我)?(?:现在)?(?:要)?(?:给你)?(?:派|布置|安排|交代)(?:给你)?(?:一个|一项|这项)?任务(?:就是|是)?",
        # Separate the task-introduction frame from the actual assignment.
        # This applies across artifact types: “这个任务就是在桌面生成 PDF”
        # carries an action, format and destination, but still no subject.
        r"(?:(?:这个|这项|本次|当前)?任务)(?:就是|是|要求(?:是)?|内容(?:是|为)?|目标(?:是|为)?)?",
        r"(?:(?:your|the|this)\s+)?(?:task|assignment)(?:\s+(?:is(?:\s+to)?|requires?|will\s+be))?",
        r"\b(?:on|to|in)\s+(?:(?:my|the)\s+)?desktop\b",
    )
    actionable: list[str] = []
    for clause in clauses:
        normalized = clause
        # A transcription can omit punctuation between short utterances. Strip
        # consecutive opening chatter before deciding whether anything useful
        # remains in the clause.
        changed = True
        while changed and normalized:
            changed = False
            for pattern in meta_patterns:
                next_value = re.sub(
                    rf"^(?:{pattern})[\s,，:：-]*",
                    "",
                    normalized,
                    count=1,
                    flags=re.IGNORECASE,
                ).strip()
                if next_value != normalized:
                    normalized = next_value
                    changed = True
                    break
        # Spoken end-of-turn markers cannot become document subject matter.
        normalized = re.sub(
            r"[\s,，:：-]*(?:我说完了|说完了|结束了?|以上)$",
            "",
            normalized,
            flags=re.IGNORECASE,
        ).strip()
        if not normalized or any(
            re.fullmatch(pattern, normalized, flags=re.IGNORECASE) for pattern in meta_patterns
        ):
            continue
        # The supported intake languages are Chinese and English. Whisper can
        # occasionally hallucinate a short Korean/Japanese phrase from silence
        # after the user has finished speaking. An isolated unsupported-script
        # clause must never fill a task gap and trigger execution.
        if re.search(r"[\u3040-\u30ff\uac00-\ud7af]", normalized) and not re.search(
            r"[\u3400-\u9fff]", normalized
        ):
            continue
        if _is_intake_interaction_feedback(normalized):
            continue
        actionable.append(normalized)
    return "。".join(actionable).strip()


def _is_intake_interaction_feedback(clause: str) -> bool:
    """Separate corrections about the intake UI from the requested artifact.

    During clarification a user may say “第一轮提问这里还有 bug”.  That is a
    correction to the colleague, not an answer to “Word 里写什么”.  Conversely,
    an explicit action such as “修复第一轮提问的 bug” is a real assignment and
    must be preserved.
    """
    lowered = clause.lower()
    explicit_task_action = re.search(
        r"(?:帮我|请|需要你|我要你|你来)?(?:修复|修改|分析|整理|记录|写|生成|输出|创建|制作|实现)",
        lowered,
    )
    if explicit_task_action:
        return False
    feedback_signal = any(
        marker in lowered
        for marker in ("bug", "不对", "不应该", "没理解", "没有理解", "还是有问题")
    )
    interaction_signal = any(
        marker in lowered
        for marker in (
            "第一轮",
            "第二轮",
            "提问",
            "你问",
            "你回答",
            "赛博同事",
            "挖坑",
            "填坑",
            "这个界面",
            "这里",
        )
    )
    return feedback_signal and interaction_signal


def _requirement_conflict_question(transcript: str) -> str:
    """Find one concrete choice where two hard requirements disagree.

    This is intentionally evidence based: both sides must state a hard rule and
    be joined by an explicit contrast.  Optional preferences such as “简洁，
    但是好看” do not become blockers.  Quoting the competing clauses makes the
    question task-specific and lets the user fill exactly the hole they dug.
    """
    actionable = _actionable_task_text(transcript)
    if not actionable:
        return ""
    hard_rule = re.compile(
        r"(?:要求|规定|必须|只能|不能|不允许|务必|need to|must|only|cannot|can't|required)",
        flags=re.IGNORECASE,
    )
    contrast = re.compile(r"(?:但是|但|可是|然而|不过|相反|而(?!且)|\bbut\b|\bhowever\b)")
    clauses = [
        clause.strip(" ，。！？!?；;:")
        for clause in re.split(r"[。！？!?；;\n]+", actionable)
        if clause.strip(" ，。！？!?；;:")
    ]
    for clause in clauses:
        match = contrast.search(clause)
        if not match:
            continue
        left = clause[: match.start()].strip(" ，。！？!?；;:")
        right = clause[match.end() :].strip(" ，。！？!?；;:")
        if not left or not right or not hard_rule.search(left) or not hard_rule.search(right):
            continue
        if _requirements_are_compatible(left, right):
            continue
        left = " ".join(left.split())[-80:]
        right = " ".join(right.split())[:80]
        if _contains_cjk(transcript):
            return f"“{left}”和“{right}”不能同时满足。第一版以哪一项为准？"
        return (
            f"“{left}” and “{right}” conflict. Which requirement should govern the first version?"
        )
    return ""


def _requirements_are_compatible(left: str, right: str) -> bool:
    """Avoid flagging a contrast that merely adds a compatible constraint."""
    normalized = f"{left} {right}".lower()
    # A prohibition followed by its safe alternative is a complete boundary,
    # not a decision the user still owes us.
    safe_pairs = (
        ("不要花钱", "本地"),
        ("不能付费", "本地"),
        ("不付费", "免费"),
        ("不要发布", "本地"),
        ("do not spend", "local"),
        ("no paid", "free"),
    )
    return any(first in normalized and second in normalized for first, second in safe_pairs)


def _contextual_start_blocker(transcript: str) -> str:
    """Return one task-specific blocker only when work truly cannot start.

    This is deliberately a small deterministic safety net, not a replacement
    for model reasoning.  It covers the high-frequency failure modes that must
    remain correct during provider outages and never exposes checklist fields.
    """
    actionable = _actionable_task_text(transcript)
    chinese = _contains_cjk(transcript)
    if not actionable:
        return (
            "你希望我现在具体处理哪件事？"
            if chinese
            else "What specific task would you like me to handle now?"
        )

    unresolved_reference = _unresolved_prior_reference(actionable)
    if unresolved_reference:
        if chinese:
            return (
                f"你说的“{unresolved_reference}”在这轮新任务里还没有具体内容。"
                "请直接说明内容，或者打开对应材料。"
            )
        return (
            f"“{unresolved_reference}” is not defined in this new task. "
            "Please describe it or open the relevant material."
        )

    output_format = _named_output_format(actionable)
    if output_format and not _has_artifact_subject(actionable):
        if chinese:
            labels = {
                "Word 文档": "这个 Word 文档需要整理或记录哪些内容？",
                "PDF 文件": "这个 PDF 文件需要包含哪些内容？",
                "PowerPoint 演示文稿": "这份演示文稿要讲什么主题，面向谁使用？",
                "Excel 工作簿": "这个表格需要记录哪些数据或字段？",
                "Markdown 文档": "这个 Markdown 文档需要整理哪些内容？",
            }
            return labels.get(output_format, f"这个{output_format}需要包含哪些内容？")
        return f"What content should the {output_format} contain?"

    lowered = actionable.lower()
    if re.search(r"预实验|跑实验|实验一下|baseline|基线|复现", lowered) and not re.search(
        r"验证|假设|想法|模型|算法|代码|数据|论文|方法|指标|结果|仓库|项目",
        lowered,
    ):
        return (
            "这个实验要验证什么想法，以及目前有哪份代码、数据或论文可以作为起点？"
            if chinese
            else "What should this experiment test, and what code, data, or paper can I start from?"
        )
    if re.search(
        r"课程(?:项目|设计|大作业)|大作业|course project|assignment", lowered
    ) and not _has_project_scope(actionable):
        return (
            "这个课程项目要解决什么问题，老师要求第一版做到什么程度？"
            if chinese
            else "What problem should this course project solve, and what must its first version include?"
        )

    bare_actions = (
        (r"(?:帮我|请|麻烦)?整理(?:一下)?", "你希望我整理哪部分内容？"),
        (r"(?:帮我|请|麻烦)?分析(?:一下)?", "你希望我分析哪个对象或问题？"),
        (r"(?:帮我|请|麻烦)?修复(?:一下)?", "你希望我修复哪个问题或功能？"),
        (r"(?:帮我|请|麻烦)?修改(?:一下)?", "你希望我修改哪个文件、内容或功能？"),
        (r"(?:帮我|请|麻烦)?写(?:一下)?", "你希望我写什么内容，给谁使用？"),
        (r"(?:帮我|请|麻烦)?做(?:一下)?", "你希望我具体完成什么事情？"),
    )
    compact = re.sub(r"[\s，。！？!?；;]", "", actionable)
    for pattern, question in bare_actions:
        if re.fullmatch(pattern, compact):
            return question if chinese else _contextual_unknown_blocker(transcript)
    return ""


def _unresolved_prior_reference(text: str) -> str:
    """Find a reference to context that is outside the current task boundary.

    A fresh intake deliberately does not inherit another task's conversation.
    Therefore phrases such as “刚才说的那个方案” cannot be grounded by an
    arbitrary captured screen. The user must either name the content in this
    intake or visibly open the corresponding material.
    """
    chinese_match = re.search(
        r"(?:我(?:们)?\s*)?(?:刚刚|刚才|之前|前面|上面)"
        r"(?:\s*(?:说|提|讲|聊|提到|讨论)(?:过|的)?)?\s*"
        r"(?:的\s*)?"
        r"((?:那个|这个|那份|这份)?\s*"
        r"(?:方案|计划|内容|材料|文档|文件|项目|东西))",
        text,
        flags=re.IGNORECASE,
    )
    if chinese_match:
        reference = re.sub(r"\s+", "", chinese_match.group(1))
        # A clarification answer is appended to the original intake transcript.
        # Do not keep treating the first mention as unresolved when a later turn
        # explicitly defines it (for example: “那个方案就是把所有话整理到 Word”).
        # This is intentionally reference-agnostic so the same fill-the-gap flow
        # works for plans, materials, documents, projects, and other task objects.
        later_text = text[chinese_match.end() :]
        reference_noun_match = re.search(r"(?:方案|计划|内容|材料|文档|文件|项目|东西)$", reference)
        reference_noun = reference_noun_match.group(0) if reference_noun_match else reference
        definition = re.search(
            rf"(?:我(?:刚才|刚刚|之前)?说的)?"
            rf"(?:那个|这个|那份|这份)?\s*{re.escape(reference_noun)}\s*"
            r"(?:指的是|具体(?:是|指)|就是|是)\s*"
            r"([^\n。！？!?]{2,})",
            later_text,
            flags=re.IGNORECASE,
        )
        if definition and _has_meaningful_reference_definition(definition.group(1)):
            return ""
        return reference

    english_match = re.search(
        r"\b((?:that|the|this)\s+(?:plan|proposal|idea|document|file|project|material))"
        r"\s+(?:we|i|you)\s+(?:just|previously|earlier)\s+"
        r"(?:discussed|mentioned|described|talked\s+about)\b",
        text,
        flags=re.IGNORECASE,
    )
    if english_match:
        return " ".join(english_match.group(1).split())
    return ""


def _has_meaningful_reference_definition(value: str) -> bool:
    """Return whether a clarification supplies usable content, not a deferral."""
    normalized = re.sub(r"\s+", "", value).strip("，,；;：:")
    if len(normalized) < 2:
        return False
    vague_only = (
        r"(?:那个|这个|它|之前的|刚才的|刚刚的)",
        r"(?:不知道|不清楚|没想好|还没定|之后再说|以后再说)",
    )
    return not any(re.fullmatch(pattern, normalized) for pattern in vague_only)


def _contextual_unknown_blocker(transcript: str) -> str:
    """Ask for the missing object/scope without presenting a template menu."""
    actionable = _actionable_task_text(transcript)
    if _contains_cjk(transcript):
        if "整理" in actionable:
            return "你希望我整理哪个对象，以及需要保留哪些内容？"
        if "分析" in actionable:
            return "你希望我分析哪个对象，以及要判断什么问题？"
        if any(marker in actionable for marker in ("修复", "修改")):
            return "请指出需要修复或修改的对象，以及现在具体哪里不符合预期。"
        if any(marker in actionable for marker in ("写", "生成", "输出", "制作")):
            return "请说明要生成的内容主题，以及主要给谁使用。"
        return "请说明这次需要我处理的具体对象和目标。"
    return "Please specify the concrete object to work on and the goal for this task."


def _is_generic_intake_question(question: str) -> bool:
    """Detect form-like questions that do not reference this task's content."""
    normalized = question.lower()
    markers = (
        "demo、草稿",
        "demo, draft",
        "具体结果",
        "交付什么结果",
        "最终交付什么",
        "目前已经做到哪一步",
        "需要我从哪里开始",
        "有哪些必须遵守的要求",
        "当前有什么会阻止",
        "还有哪项背景",
        "有哪份必须使用的材料",
        "对象、范围或要求",
        "concrete result",
        "what outcome",
        "what should i deliver",
        "对象、范围或要求",
        "object, scope, or requirement",
    )
    return any(marker in normalized for marker in markers)


def _question_addresses_contextual_gap(
    question: str,
    *,
    blocker: str,
    transcript: str,
) -> bool:
    """Keep a model-authored question only when it fills the detected hole."""
    if _is_generic_intake_question(question):
        return False
    normalized = question.lower()
    if _named_output_format(_actionable_task_text(transcript)):
        return any(
            marker in normalized
            for marker in (
                "内容",
                "主题",
                "写什么",
                "整理什么",
                "记录什么",
                "包含哪些",
                "哪些数据",
                "哪些字段",
                "面向谁",
                "content",
                "topic",
                "subject",
                "data or fields",
            )
        )
    if "课程项目" in blocker or "course project" in blocker.lower():
        return any(
            marker in normalized
            for marker in ("选题", "问题", "要求", "功能", "范围", "做到", "目标", "topic", "scope")
        )
    if "实验" in blocker or "experiment" in blocker.lower():
        return any(
            marker in normalized
            for marker in (
                "验证",
                "想法",
                "假设",
                "代码",
                "数据",
                "论文",
                "方法",
                "目标",
                "起点",
                "test",
                "hypothesis",
                "code",
                "data",
                "paper",
            )
        )
    return any(
        marker in normalized
        for marker in ("哪个", "哪部分", "什么内容", "对象", "问题", "目标", "which", "what")
    )


def _has_artifact_subject(text: str) -> bool:
    """Return whether a format request also says what belongs in the artifact."""
    # Work from the assignment rather than the surrounding conversation. This
    # prevents greetings, “the task is…”, destination phrases and turn-ending
    # words from impersonating document content when the model is unavailable.
    residue = _actionable_task_text(text).lower()
    cleanup_patterns = (
        # Remove a leading spoken addressee/location frame before the command,
        # e.g. “你现在在我桌面输出一个 Word”. It describes where/how to act,
        # not what the document should contain.
        r"^(?:请|麻烦)?(?:你|您)(?:现在)?(?:在(?:我(?:的)?)?桌面(?:上)?)?",
        r"^(?:请|麻烦)?(?:现在)?在(?:我(?:的)?)?桌面(?:上)?",
        r"(?:(?:这个|这项|本次|当前)?任务)(?:就是|是|要求(?:是)?|内容(?:是|为)?|目标(?:是|为)?)?",
        r"(?:(?:your|the|this)\s+)?(?:task|assignment)(?:\s+(?:is(?:\s+to)?|requires?|will\s+be))?",
        r"\b(?:on|to|in)\s+(?:(?:my|the)\s+)?desktop\b",
        r"\b(?:word|docx?|pdf|pptx?|powerpoint|xlsx?|excel|markdown)\b",
        r"(?:word|pdf|markdown)\s*(?:文档|文件)?",
        r"(?:文档|文件|演示文稿|幻灯片|工作簿|电子表格|表格)",
        r"\b(?:document|file|presentation|slide\s+deck|workbook|spreadsheet|table)\b",
        r"(?:帮我|请|麻烦|我要|我想要|希望你|需要你|给我)",
        # Spoken instructions are often transcribed as “你输出一个 Word” or
        # “你帮我做一个 PDF”.  Here “你” is the addressee, not the artifact's
        # subject.  Restrict removal to a pronoun immediately followed by an
        # action so content such as “把你的课程要求整理成 Word” stays intact.
        r"(?:你|您)(?=(?:来|帮我|给我)?(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到))",
        r"(?:来|帮我|给我)(?=(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到))",
        r"(?:写|生成|创建|制作|输出|导出|保存|交付|做成|整理成|记录到|放到)",
        r"\b(?:write|generate|create|make|export|save|deliver|produce|put)\b",
        r"(?:一个|一份|这个|这份|最终|最后|到我的桌面|到桌面|在桌面|桌面上)",
        r"\b(?:a|an|one|final)\b",
        r"(?:格式|排版|样式|细节)?(?:你自己|由你|都由你)(?:决定|看着办)",
        r"(?:其他|其余)(?:细节)?(?:你决定|都可以)",
        r"(?:随便|默认即可|按默认|简洁一点|正式一点|美观一点|不要太长)",
        r"(?:用|使用)?(?:中文|英文|简体中文|繁体中文)",
        r"(?:不超过|控制在|大约|约)?\s*\d+\s*(?:字|页|段|分钟)(?:以内|左右)?",
    )
    for pattern in cleanup_patterns:
        residue = re.sub(pattern, " ", residue, flags=re.IGNORECASE)
    residue = re.sub(r"[\s，。！？!?；;、:：/\\._-]+", "", residue)
    if residue in {"你", "您", "我", "给我", "就是", "内容", "结果", "任务"}:
        return False
    return len(residue) >= 2


def _has_project_scope(text: str) -> bool:
    """Return whether a project request names a topic, requirement, or artifact."""
    # “数据结构课程大作业” names the course, not the assignment's selected
    # object or requirement.  Remove that compound label before checking the
    # remaining text for an actual scope marker.
    normalized = re.sub(r"数据结构", "", text.lower())
    scope_markers = (
        "题目",
        "选题",
        "主题",
        "要求",
        "实现",
        "功能",
        "算法",
        "系统",
        "可视化",
        "报告",
        "代码",
        "数据",
        "problem",
        "requirement",
        "implement",
        "visualizer",
        "report",
        "code",
    )
    return any(marker in normalized for marker in scope_markers)


def _looks_like_executable_experiment(text: str) -> bool:
    """Return whether an experiment already states what it should investigate.

    Code/data availability and paid compute can be discovered during research
    and asked in round two.  The first round only blocks when even the
    hypothesis or target is absent.
    """
    normalized = text.lower()
    return bool(
        re.search(r"预实验|跑实验|实验一下|baseline|基线|复现", normalized)
        and re.search(r"验证|假设|是否|比较|对比|模型|算法|方法|准确率|性能|效果", normalized)
    )


def _looks_like_concrete_deliverable(text: str) -> bool:
    """Return whether the user named both an action and a tangible low-risk output."""
    normalized = text.strip().lower()
    if not normalized:
        return False

    chinese_actions = (
        "帮我",
        "我要",
        "我想要",
        "希望你",
        "需要你",
        "给我",
        "做一个",
        "写",
        "生成",
        "创建",
        "修改",
        "修复",
        "输出",
        "交付",
        "要交",
        "记录",
        "提取",
        "识别",
        "读取",
        "保存",
        "转换",
        "检查",
        "对比",
        "查找",
        "制作",
        "整理",
        "列出",
        "画",
        "分析",
        "实现",
        "告诉我",
    )
    chinese_outputs = (
        "demo",
        "示例",
        "例子",
        "草稿",
        "初稿",
        "本地原型",
        "最小原型",
        "简单原型",
        "最小版本",
        "代码",
        "脚本",
        "页面",
        "网页",
        "摘要",
        "总结",
        "清单",
        "列表",
        "表格",
        "图表",
        "测试用例",
        "文档",
        "word",
        "docx",
        "pdf",
        "ppt",
        "pptx",
        "powerpoint",
        "演示文稿",
        "excel",
        "xlsx",
        "markdown",
        "文件",
        "内容",
        "文字",
        "标题",
        "答案",
        "报告",
        "分析结论",
        "原因",
        "建议",
        "结果",
    )
    if any(action in normalized for action in chinese_actions) and any(
        output in normalized for output in chinese_outputs
    ):
        return True

    return bool(
        re.search(
            r"\b(build|create|write|fix|make|analy[sz]e|implement|give|produce|draft)\b"
            r".{0,80}\b(demo|example|draft|local prototype|minimal prototype|proof of concept|"
            r"poc|code|script|page|summary|list|table|chart|test case|document|report|result|"
            r"pdf|word|docx?|pptx?|powerpoint|excel|xlsx?|markdown)\b",
            normalized,
            flags=re.DOTALL,
        )
    )


def _has_consequential_intent(text: str) -> bool:
    """Return whether a requested action still needs an execution boundary.

    Negative constraints such as “不要花钱” are already decisions, not risky
    intents.  Treating the word “付费” alone as a risk made the colleague ask
    users to authorize exactly what they had prohibited.
    """
    return bool(_pending_consequential_kinds(text))


def _pending_consequential_kinds(text: str) -> list[str]:
    normalized = " ".join(text.strip().lower().split())
    pending: list[str] = []

    paid = any(
        marker in normalized
        for marker in ("花钱", "付费", "购买", "租用", "充值", "spend", "purchase", "paid")
    )
    no_spend = any(
        marker in normalized
        for marker in (
            "不要花钱",
            "不能花钱",
            "不花钱",
            "不付费",
            "不能付费",
            "不要付费",
            "禁止付费",
            "零预算",
            "预算为零",
            "免费方案",
            "不能使用付费算力",
            "不要使用付费算力",
            "do not spend",
            "don't spend",
            "no paid",
            "zero budget",
            "free only",
        )
    ) or bool(
        re.search(
            r"(?:不要|不能|不允许|禁止|不得|不使用).{0,18}(?:花钱|付费|购买|租用|充值|付费算力)",
            normalized,
        )
    )
    if paid and not no_spend:
        pending.append("paid")

    external = any(
        marker in normalized
        for marker in (
            "部署",
            "上线",
            "发布",
            "发给",
            "发到",
            "发送给",
            "deploy",
            "publish",
            "send to",
        )
    )
    no_external = any(
        marker in normalized
        for marker in (
            "不要部署",
            "不部署",
            "不需要部署",
            "无需部署",
            "不要上线",
            "不上线",
            "不要发布",
            "不发布",
            "不要发送",
            "不发送",
            "不能发送",
            "只保存在本地",
            "仅保存在本地",
            "do not deploy",
            "do not publish",
            "do not send",
            "local only",
        )
    ) or bool(
        re.search(
            r"(?:不要|不能|不允许|禁止|不得).{0,18}(?:部署|上线|发布|发送|发给|发到)",
            normalized,
        )
    )
    if external and not no_external:
        pending.append("external")

    destructive = any(
        marker in normalized
        for marker in ("删除", "清空", "覆盖", "delete", "remove all", "overwrite")
    )
    no_destructive = any(
        marker in normalized
        for marker in (
            "不要删除",
            "不能删除",
            "不要清空",
            "不要覆盖",
            "保留原文件",
            "do not delete",
            "do not overwrite",
        )
    ) or bool(
        re.search(
            r"(?:不要|不能|不允许|禁止|不得).{0,18}(?:删除|清空|覆盖)",
            normalized,
        )
    )
    if destructive and not no_destructive:
        pending.append("destructive")

    sensitive = any(
        marker in normalized
        for marker in ("密码", "密钥", "api key", "secret", "生产环境", "production")
    )
    sensitive_forbidden = any(
        marker in normalized
        for marker in (
            "不要使用密码",
            "不要读取密码",
            "不要使用密钥",
            "不要读取密钥",
            "不要暴露密钥",
            "不要操作生产环境",
            "不要动生产环境",
            "仅测试环境",
            "do not use credentials",
            "do not expose secrets",
            "do not touch production",
            "test environment only",
        )
    )
    if sensitive and not sensitive_forbidden:
        pending.append("sensitive")
    return pending


def _consequential_authorization_is_explicit(text: str) -> bool:
    """Return whether the user already supplied a narrow, actionable permission.

    A bare “可以/yes” is deliberately insufficient.  Paid work needs a stated
    cap; external or destructive work needs an explicit action and target.  The
    second-stage executor still performs its own tool boundary check.
    """
    normalized = " ".join(text.lower().split())
    pending = _pending_consequential_kinds(normalized)
    if not pending:
        return True
    if "paid" in pending:
        has_cap = bool(
            re.search(
                r"(?:预算|费用|花费|cost|budget).{0,16}(?:不超过|上限|最多|within|limit|max)"
                r".{0,12}(?:\d+(?:\.\d+)?|免费|free)",
                normalized,
            )
            or re.search(r"(?:不超过|最多|上限)\s*(?:人民币|rmb|¥|￥|\$)?\s*\d+", normalized)
        )
        has_consent = any(
            marker in normalized
            for marker in ("可以", "允许", "授权", "直接", "approved", "proceed")
        )
        if not (has_cap and has_consent):
            return False
    if "external" in pending and not any(
        marker in normalized
        for marker in (
            "直接发布",
            "允许发布",
            "授权发布",
            "直接发送给",
            "允许发送给",
            "授权发送给",
            "直接部署到",
            "允许部署到",
            "授权部署到",
            "authorized to publish",
            "authorized to send",
            "authorized to deploy",
        )
    ):
        return False
    if "destructive" in pending and not any(
        marker in normalized
        for marker in (
            "授权删除",
            "确认删除",
            "允许清空",
            "确认清空",
            "允许覆盖",
            "确认覆盖",
            "authorized to delete",
            "authorized to overwrite",
        )
    ):
        return False
    return "sensitive" not in pending or any(
        marker in normalized
        for marker in (
            "允许访问",
            "授权访问",
            "允许操作生产环境",
            "授权操作生产环境",
            "authorized to access",
            "authorized for production",
        )
    )


def _consequential_confirmation_question(transcript: str) -> str:
    """Ask about the concrete unresolved boundary, never a generic risk menu."""
    kinds = _pending_consequential_kinds(transcript)
    chinese = _contains_cjk(transcript)
    if "paid" in kinds:
        return (
            "这一步会使用付费资源。请确认允许使用的平台和本次费用上限；确认前我只做免费或本地工作。"
            if chinese
            else "This step uses paid resources. Which service may I use, and what is the spending cap?"
        )
    if "external" in kinds:
        return (
            "这一步会把内容发送、发布或部署到外部。请确认具体目标，并授权我实际提交；确认前我只生成本地成果。"
            if chinese
            else "This step sends, publishes, or deploys externally. Confirm the exact target and authorize the submission."
        )
    if "destructive" in kinds:
        return (
            "这一步会删除、清空或覆盖现有内容。请确认具体对象，并授权我执行这个不可逆操作。"
            if chinese
            else "This step deletes or overwrites existing content. Confirm the exact target and authorize the irreversible action."
        )
    return (
        "这一步会接触密钥或生产环境。请确认允许操作的具体范围；确认前我不会执行。"
        if chinese
        else "This step touches secrets or production. Confirm the exact authorized scope before I proceed."
    )


def _normalize_blocking_questions(raw_questions: list[Any], *, transcript: str) -> list[str]:
    chinese_intake = _contains_cjk(transcript)
    translations = {
        "what outcome should this task achieve": "你希望我最终交付什么结果？",
        "what is the current state or starting point": "目前已经做到哪一步，需要我从哪里开始？",
        "what constraints, requirements, or limits apply": "有哪些必须遵守的要求或限制？",
        "what problem or blocker needs to be addressed": "当前有什么会阻止我开始的问题？",
        "what background context matters for this task": "还有哪项背景会直接影响执行？",
        "what files, images, links, or references should be used": "有哪份必须使用的材料或参考文件？",
    }
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_question in raw_questions:
        question = str(raw_question).strip()
        if not question:
            continue
        if chinese_intake and not _contains_cjk(question):
            lowered = question.lower().rstrip("?. ")
            question = next(
                (translated for marker, translated in translations.items() if marker in lowered),
                _localized_model_question(question, transcript),
            )
        if _is_generic_intake_question(question):
            continue
        if _question_is_already_answered(question, transcript):
            continue
        if not question or question in seen:
            continue
        seen.add(question)
        normalized.append(question)
        if len(normalized) == 1:
            break
    return normalized


def _raw_readiness_questions(data: dict[str, Any], *, transcript: str) -> list[Any]:
    """Accept the evidence-based schema while restoring older saved replies."""
    raw_gaps = data.get("blocking_gaps")
    if isinstance(raw_gaps, list):
        grounded: list[Any] = []
        normalized_transcript = " ".join(transcript.lower().split())
        for gap in raw_gaps:
            if not isinstance(gap, dict):
                continue
            question = str(gap.get("question", "")).strip()
            evidence = " ".join(str(gap.get("evidence", "")).lower().split()).strip("“”\"' ")
            missing_decision = str(gap.get("missing_decision", "")).strip()
            why_blocking = str(gap.get("why_blocking", "")).strip()
            if (
                question
                and evidence
                and missing_decision
                and why_blocking
                and evidence in normalized_transcript
            ):
                grounded.append(question)
        return grounded
    raw_questions = data.get("blocking_questions", [])
    return raw_questions if isinstance(raw_questions, list) else []


def _localized_model_question(question: str, transcript: str) -> str:
    """Localize a grounded model blocker or discard an ungrounded one."""
    lowered = question.lower()
    if any(marker in lowered for marker in ("dataset", "data set")):
        return "这次实验或分析要使用哪个数据集？"
    if any(marker in lowered for marker in ("repository", "repo", "codebase")):
        return "这项任务要以哪个代码仓库或项目目录为起点？"
    if any(marker in lowered for marker in ("recipient", "send to", "publish to", "deploy to")):
        return _consequential_confirmation_question(transcript)
    if any(marker in lowered for marker in ("budget", "cost", "spend")):
        return _consequential_confirmation_question(transcript)
    if any(marker in lowered for marker in ("conflict", "which requirement")):
        return _requirement_conflict_question(transcript)
    return _contextual_start_blocker(transcript)


def _explicit_facts_from_segment(text: str) -> list[dict[str, str]]:
    """Extract high-confidence facts that must not depend on model availability."""
    facts: list[dict[str, str]] = []
    extractors = (
        ("output_format", _named_output_format),
        ("response_language", _named_response_language),
        ("implementation_stack", _named_implementation_stack),
        ("deadline", _named_deadline),
        ("budget", _named_budget),
        ("dataset", _named_dataset),
    )
    for key, extractor in extractors:
        value = extractor(text)
        if value:
            facts.append({"key": key, "value": value})
    return facts


def _merge_filled_facts(
    model_facts: list[Any], deterministic_facts: list[dict[str, str]]
) -> list[Any]:
    """Prefer explicit local facts while preserving other model-derived fields."""
    model_keys = {
        _normalize_key(str(fact.get("key", ""))) for fact in model_facts if isinstance(fact, dict)
    }
    missing_local_facts = [
        fact for fact in deterministic_facts if _normalize_key(fact["key"]) not in model_keys
    ]
    return [*model_facts, *missing_local_facts]


def _named_output_format(text: str) -> str:
    normalized = text.lower()
    formats = (
        (r"\b(?:word|docx?)\b|word\s*文档", "Word 文档"),
        (r"\bpdf\b|pdf\s*文件", "PDF 文件"),
        (r"\b(?:pptx?|powerpoint)\b|幻灯片", "PowerPoint 演示文稿"),
        (r"\b(?:xlsx?|excel)\b|电子表格", "Excel 工作簿"),
        (r"\bmarkdown\b|\.md\b", "Markdown 文档"),
    )
    return next((label for pattern, label in formats if re.search(pattern, normalized)), "")


def _named_response_language(text: str) -> str:
    normalized = text.lower()
    languages = (
        (r"中英(?:文)?双语|中文和英文|chinese\s+and\s+english|bilingual", "中英双语"),
        (r"简体中文|用中文|中文输出|write\s+in\s+chinese", "简体中文"),
        (r"用英文|英文输出|write\s+in\s+english", "英文"),
    )
    return next((label for pattern, label in languages if re.search(pattern, normalized)), "")


def _named_implementation_stack(text: str) -> str:
    matches = re.findall(
        r"(?i)(?<![\w.])(?:python|java(?:script)?|typescript|c\+\+|c#|go|rust|"
        r"react|vue|svelte|next\.js|electron|spring\s*boot|pytorch|tensorflow|django|flask)(?![\w.])",
        text,
    )
    return "、".join(dict.fromkeys(match.strip() for match in matches))


def _named_deadline(text: str) -> str:
    normalized = " ".join(text.split())
    match = re.search(
        r"(?:今天|明天|后天|本周|这周|下周|月底|周[一二三四五六日天]|"
        r"\d{1,2}\s*(?:月|/|-)\s*\d{1,2}\s*(?:日|号)?|"
        r"\d{4}-\d{1,2}-\d{1,2}|today|tomorrow|this week|next week)"
        r"(?:.{0,12}(?:前|之前|以前|截止|完成|交付|due|deadline))?",
        normalized,
        flags=re.IGNORECASE,
    )
    return match.group(0).strip() if match else ""


def _named_budget(text: str) -> str:
    normalized = " ".join(text.split())
    match = re.search(
        r"(?:预算|费用|花费|cost|budget).{0,18}(?:人民币|rmb|¥|￥|\$)?\s*\d+(?:\.\d+)?\s*(?:元|块|美元|usd)?"
        r"|(?:不超过|最多|上限)\s*(?:人民币|rmb|¥|￥|\$)?\s*\d+(?:\.\d+)?\s*(?:元|块|美元|usd)?"
        r"|(?:不要花钱|不付费|免费方案|zero[- ]cost)",
        normalized,
        flags=re.IGNORECASE,
    )
    return match.group(0).strip() if match else ""


def _named_dataset(text: str) -> str:
    match = re.search(
        r"(?:数据集|dataset)\s*(?:就?用|使用|采用|是|is|use|using|:|：)?\s*"
        r"([A-Za-z0-9_.\-/\u3400-\u9fff]{2,80})",
        text,
        flags=re.IGNORECASE,
    )
    return match.group(1).strip("，。,. ") if match else ""


def _explicit_blocking_questions(transcript: str) -> list[str]:
    """Find gaps the user explicitly reserved for a later decision.

    We intentionally avoid inventing fields here.  A question is created only
    when the user's own words mark a decision as unknown or user-controlled.
    """
    normalized = " ".join(transcript.split())
    unresolved_markers = (
        "还没决定",
        "没有决定",
        "尚未决定",
        "还没确定",
        "没有确定",
        "尚未确定",
        "还没选",
        "没有选",
        "必须由我确认",
        "需要我确认",
        "不要替我决定",
        "之后再告诉你",
        "not decided",
        "not determined",
        "haven't decided",
        "must ask me",
    )
    categories = (
        (("选题", "主题", "方向", "topic"), "请确认这次要采用的选题或方向。"),
        (("技术栈", "框架", "语言", "framework", "stack"), "请确认这次要采用的技术栈或框架。"),
        (("数据集", "dataset"), "请确认这次要使用的数据集。"),
        (("指标", "评价标准", "metric"), "请确认判断结果是否达标的指标。"),
        (("截止", "时间", "deadline"), "请确认必须完成的时间节点。"),
        (("预算", "费用", "付费", "budget", "cost"), "请确认本次允许的预算上限。"),
        (("格式", "交付", "输出", "format", "deliverable"), "请确认最终需要的交付形式。"),
    )
    delegated_markers = (
        "你直接决定",
        "你来决定",
        "你自己决定",
        "你直接选",
        "你来选",
        "你自己选",
        "不用问我",
        "不需要我确认",
        "无需确认",
        "use your judgment",
        "you decide",
    )
    questions: list[str] = []
    # Associate an unresolved marker only with its own sentence. Looking at
    # the whole transcript used to ask about an already-set topic merely
    # because a later sentence said that the colour palette was undecided.
    clauses = [part.strip() for part in re.split(r"[。！？!?;；\n]+", normalized) if part.strip()]
    for index, clause in enumerate(clauses):
        lowered = clause.lower()
        if not any(marker in lowered for marker in unresolved_markers):
            continue
        if any(marker in lowered for marker in delegated_markers):
            continue
        matched_category = next(
            (
                (markers, candidate)
                for markers, candidate in categories
                if any(marker in lowered for marker in markers)
            ),
            None,
        )
        markers, question = matched_category or (
            (),
            "你刚才保留了一项必须由你决定的关键选择，请确认具体采用哪一个方案。",
        )

        # Intake is chronological.  A definite later sentence fills an older
        # hole, while a later "又没决定" reopens it.  Only scan forward from
        # this uncertainty so the user's latest statement wins.
        later_clauses = clauses[index + 1 :]
        if markers and any(
            _later_clause_resolves_gap(
                later_clause,
                category_markers=markers,
                question=question,
                unresolved_markers=unresolved_markers,
                delegated_markers=delegated_markers,
            )
            for later_clause in later_clauses
        ):
            continue
        if question not in questions:
            questions.append(question)
        if len(questions) == 2:
            break
    return questions


def _later_clause_resolves_gap(
    clause: str,
    *,
    category_markers: tuple[str, ...],
    question: str,
    unresolved_markers: tuple[str, ...],
    delegated_markers: tuple[str, ...],
) -> bool:
    """Return whether a later utterance definitively closes one reserved gap."""
    lowered = clause.lower()
    if any(marker in lowered for marker in unresolved_markers):
        return False
    # A value extractor can identify the answer even when the later sentence
    # omits the field name, for example "最后明天之前交付" after asking about
    # the deadline.
    if _question_is_already_answered(question, clause):
        return True
    if not any(marker in lowered for marker in category_markers):
        return False
    if any(marker in lowered for marker in delegated_markers):
        return True
    assignment_markers = (
        "就用",
        "使用",
        "采用",
        "确定为",
        "确定",
        "选择",
        "选用",
        "定为",
        "就是",
        "指标用",
        "metric is",
        "use ",
        "using ",
        "is ",
    )
    return any(marker in lowered for marker in assignment_markers)


def _question_is_already_answered(question: str, transcript: str) -> bool:
    """Suppress a blocker when the authoritative transcript already contains its fact."""
    normalized_question = question.lower()
    categories = (
        (
            (
                "交付",
                "具体结果",
                "结果形式",
                "输出形式",
                "output",
                "outcome",
                "deliver",
                "result format",
            ),
            lambda: bool(
                _named_output_format(transcript) or _looks_like_concrete_deliverable(transcript)
            ),
        ),
        (("中文", "英文", "语言", "language"), lambda: bool(_named_response_language(transcript))),
        (
            ("技术栈", "框架", "编程语言", "framework", "technology", "stack"),
            lambda: bool(_named_implementation_stack(transcript)),
        ),
        (
            ("截止", "时间节点", "什么时候", "deadline", "due"),
            lambda: bool(_named_deadline(transcript)),
        ),
        (("预算", "费用", "多少钱", "budget", "cost"), lambda: bool(_named_budget(transcript))),
        (("数据集", "dataset"), lambda: bool(_named_dataset(transcript))),
        (
            ("参考", "模仿", "风格", "reference", "style"),
            lambda: bool(
                re.search(r"参考|模仿|按照|风格|reference|based on", transcript, re.IGNORECASE)
            ),
        ),
    )
    return any(
        any(marker in normalized_question for marker in markers) and answered()
        for markers, answered in categories
    )


def _contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", text))


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", value.strip().lower()).strip("_")
