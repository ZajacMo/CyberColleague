"""Rolling information checklist engine for compact stage-1 task intake."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from cybercolleague.agent import ChatMessage, ChatModel, default_chat_model

from .checklist_models import (
    InformationChecklist,
    InfoSlot,
    IntakeDelta,
    IntakeReadinessAssessment,
    SlotSource,
    SlotStatus,
    _apply_discovered,
    _apply_filled,
    _fallback_slots,
    _is_hedged,
    _normalize_key,
    _question_state,
    _slot_status,
    _slots_from_json,
)
from .consequential_gate import (
    consequential_authorization_is_explicit,
    consequential_confirmation_question,
    has_consequential_intent,
)
from .intake_guardrails import (
    _contextual_start_blocker,
    _explicit_blocking_questions,
    _explicit_facts_from_segment,
    _fallback_question,
    _fallback_readiness,
    _fallback_summary,
    _inferred_task_goal,
    _looks_like_concrete_deliverable,
    _looks_like_executable_experiment,
    _merge_filled_facts,
    _normalize_blocking_questions,
    _question_addresses_contextual_gap,
    _raw_readiness_questions,
    _requirement_conflict_question,
)

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL | re.IGNORECASE)


def _parse_json_block(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output with markdown/noise tolerance."""
    if not text.strip():
        return {}
    candidates = [text.strip()]
    fenced = _FENCED_JSON_RE.search(text)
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


@dataclass
class ChecklistEngine:
    """LLM-backed checklist builder and rolling intake updater."""

    chat_model: ChatModel = field(default_factory=default_chat_model)
    fallback_slots: bool = True

    def build_checklist(self, goal: str) -> InformationChecklist:
        """Build the initial information checklist for a task goal."""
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
        """Compute checklist changes for one segment without mutating shared state."""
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
        """Select only gaps that truly prevent useful, safe work from starting."""
        normalized_transcript = transcript.strip()
        if not normalized_transcript:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=["你希望我完成什么任务？"],
            )

        explicit_questions = _explicit_blocking_questions(normalized_transcript)
        if explicit_questions:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=explicit_questions[:1],
                inferred_goal=checklist.goal.strip()
                or " ".join(normalized_transcript.split())[:240],
            )

        conflict_question = _requirement_conflict_question(normalized_transcript)
        if conflict_question:
            return IntakeReadinessAssessment(
                ready=False,
                confidence=0.0,
                blocking_questions=[conflict_question],
                inferred_goal=_inferred_task_goal(checklist, normalized_transcript),
            )

        contextual_blocker = _contextual_start_blocker(normalized_transcript)

        if (
            (
                _looks_like_concrete_deliverable(normalized_transcript)
                or _looks_like_executable_experiment(normalized_transcript)
            )
            and not has_consequential_intent(normalized_transcript)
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
            has_consequential_intent(consequential_context)
            and not consequential_authorization_is_explicit(consequential_context)
            and not questions
        ):
            questions = [consequential_confirmation_question(consequential_context)]
        try:
            confidence = min(1.0, max(0.0, float(data.get("confidence", 0.0))))
        except (TypeError, ValueError):
            confidence = 0.0
        inferred_goal = str(data.get("inferred_goal", "")).strip()

        ready = not questions
        if ready:
            confidence = max(confidence, 0.95)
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


__all__ = [
    "ChecklistEngine",
    "InfoSlot",
    "InformationChecklist",
    "IntakeDelta",
    "IntakeReadinessAssessment",
    "SlotSource",
    "SlotStatus",
    "_apply_discovered",
    "_apply_filled",
    "_fallback_slots",
    "_is_hedged",
    "_normalize_key",
    "_parse_json_block",
    "_requirement_conflict_question",
    "_slot_status",
    "_slots_from_json",
]
