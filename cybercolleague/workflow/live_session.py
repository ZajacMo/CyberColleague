"""Stage-1 live conversation loop for watching and talking at once."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from cybercolleague.agent import ChatMessage, ChatModel, default_chat_model
from cybercolleague.context import ContextImportance, ContextItem, ContextRole, ContextSource
from cybercolleague.context.capture_store import CaptureRecord, CaptureStore
from cybercolleague.context.desktop_observer import DesktopEvent, DesktopEventType, DesktopObserver

from .deep_reading import DeepReader, DeepReadResult
from .digestion import ClarificationStyle
from .information_checklist import (
    ChecklistEngine,
    InformationChecklist,
    InfoSlot,
    IntakeDelta,
    SlotStatus,
)
from .intake_queue import IntakeQueue
from .observation_scheduler import ObservationScheduler
from .session import WorkflowSession

MODEL_UNAVAILABLE_REPLY = "模型服务暂时没有返回内容，请检查模型配置后重试。"


def _is_safe_intake_reply(reply: str, *, transcript: str) -> bool:
    """Reject leaked templates, internal narration, and surprise questions."""
    normalized = reply.strip()
    if not normalized:
        return False
    chinese_intake = bool(re.search(r"[\u3400-\u9fff]", transcript))
    if chinese_intake and not re.search(r"[\u3400-\u9fff]", normalized):
        return False
    forbidden = (
        "<think",
        "thinking process",
        "analyze user input",
        "response strategy",
        "draft construction",
        "system prompt",
        "what outcome should this task achieve",
        "what is the current state or starting point",
        "what constraints, requirements, or limits apply",
        "what problem or blocker needs to be addressed",
        "checklist",
        "检查清单",
        "内部流程",
        "提示词",
    )
    lowered = normalized.lower()
    if any(marker in lowered for marker in forbidden):
        return False
    return "？" not in normalized and re.search(r"\?\s*(?:\n|$)", normalized) is None


@dataclass
class LiveSession:
    """Stage-1 live loop: user talks while the assistant watches the screen."""

    session: WorkflowSession
    scheduler: ObservationScheduler | None = None
    chat_model: ChatModel = field(default_factory=default_chat_model)
    history: list[ChatMessage] = field(default_factory=list)
    capture_store: CaptureStore | None = None
    attach_screen: bool = True
    checklist: InformationChecklist | None = None
    checklist_engine: ChecklistEngine | None = None
    intake_queue: IntakeQueue | None = None
    deep_reader: DeepReader | None = None
    desktop_observer: DesktopObserver | None = None
    _last_attached_capture_id: str | None = field(default=None, init=False)
    _deep_questions: list[str] = field(default_factory=list, init=False)
    _intake_questions: list[str] = field(default_factory=list, init=False)
    _intake_ready: bool = field(default=False, init=False)
    _intake_confidence: float = field(default=0.0, init=False)
    _intake_assessment_fingerprint: str = field(default="", init=False)
    _active_intake_segments: list[str] = field(default_factory=list, init=False)
    _intake_segment_count: int = field(default=0, init=False)
    _voice_capture_source: str = field(default="", init=False)
    _intake_trace_id: str = field(default="", init=False)
    _intake_trace_started_at: str = field(default="", init=False)

    def start(self) -> None:
        """Start background screen observation when configured."""
        if self.scheduler is not None:
            self.scheduler.start_background()

    def stop(self) -> None:
        """Stop background screen observation when configured."""
        if self.scheduler is not None:
            self.scheduler.stop()
        if self.intake_queue is not None:
            self.intake_queue.shutdown()
            self.intake_queue = None

    def reset_task(self) -> None:
        """Clear task-specific state while preserving configured runtime adapters."""
        if self.intake_queue is not None:
            self.intake_queue.shutdown()
        self.session = type(self.session)()
        self.history.clear()
        self.checklist = None
        self.intake_queue = None
        self.deep_reader = None
        self._last_attached_capture_id = None
        self._deep_questions.clear()
        self._reset_intake_assessment()
        self._active_intake_segments.clear()
        self._intake_segment_count = 0
        self._voice_capture_source = ""
        self._intake_trace_id = ""
        self._intake_trace_started_at = ""
        if self.scheduler is not None:
            self.scheduler.ingestor.session = self.session

    def on_user_message(self, text: str) -> str:
        """Process one typed or transcribed user message."""
        messages = self._chat_messages_for_user(text)
        if not messages:
            return ""
        reply = self.chat_model.reply(messages, system=self._system_prompt()).strip()
        if not reply:
            reply = MODEL_UNAVAILABLE_REPLY
        self.history.append(ChatMessage(role="assistant", content=reply))
        return reply

    def stream_user_message(self, text: str) -> Iterator[str]:
        """Process one user message and yield assistant reply chunks."""
        messages = self._chat_messages_for_user(text)
        if not messages:
            return

        chunks: list[str] = []
        for chunk in self.chat_model.reply_stream(messages, system=self._system_prompt()):
            if not chunk:
                continue
            chunks.append(chunk)
            yield chunk
        reply = "".join(chunks).strip() or MODEL_UNAVAILABLE_REPLY
        if not chunks:
            yield reply
        self.history.append(ChatMessage(role="assistant", content=reply))

    def record_managed_exchange(self, text: str, reply: str) -> None:
        """Persist a user turn answered by the desktop-managed model session."""
        messages = self._chat_messages_for_user(text)
        normalized_reply = reply.strip()
        if messages and normalized_reply:
            self.history.append(ChatMessage(role="assistant", content=normalized_reply))

    def record_intake_reply(self, reply: str) -> None:
        """Persist the single user-visible reply produced after live intake."""
        normalized_reply = reply.strip()
        if normalized_reply and not (
            self.history
            and self.history[-1].role == "assistant"
            and self.history[-1].content == normalized_reply
        ):
            self.history.append(ChatMessage(role="assistant", content=normalized_reply))

    def record_intake_answer(self, answer: str) -> None:
        """Expose a spoken clarification as a normal user conversation turn."""
        normalized_answer = answer.strip()
        if normalized_answer and not (
            self.history
            and self.history[-1].role == "user"
            and self.history[-1].content == normalized_answer
        ):
            self.history.append(ChatMessage(role="user", content=normalized_answer))

    def start_task(self, goal: str) -> InformationChecklist:
        """Start optional rolling checklist intake for a task goal."""
        return self._start_task(goal, local=False)

    def start_task_local(self, goal: str) -> InformationChecklist:
        """Start task intake immediately with a deterministic local checklist."""
        return self._start_task(goal, local=True)

    def _start_task(self, goal: str, *, local: bool) -> InformationChecklist:
        normalized_goal = goal.strip()
        if normalized_goal and self.session.work.goal != normalized_goal:
            self.session.add_user_goal(normalized_goal)
        engine = self._checklist_engine()
        if self.intake_queue is not None:
            self.intake_queue.shutdown()
        resolved_goal = normalized_goal or self.session.work.goal
        self.checklist = (
            engine.build_checklist_local(resolved_goal)
            if local
            else engine.build_checklist(resolved_goal)
        )
        if resolved_goal:
            goal_slot = next(
                (slot for slot in self.checklist.slots if slot.key == ContextRole.GOAL.value),
                None,
            )
            if goal_slot is not None:
                goal_slot.status = SlotStatus.FILLED
                goal_slot.value = resolved_goal
        self.intake_queue = IntakeQueue(engine=engine, checklist=self.checklist)
        return self.checklist

    def answer_checklist_slot(self, slot_key: str, text: str) -> InformationChecklist:
        """Record a precise user answer for one visible checklist slot.

        If the slot doesn't exist yet, it is auto-created — the checklist
        grows dynamically as the user provides information.
        """
        normalized_key = slot_key.strip()
        normalized_text = text.strip()
        if not normalized_key or not normalized_text:
            raise ValueError("slot_key and text are required")
        if self.checklist is None:
            self.start_task_local(self.session.work.goal)
        checklist = self.checklist or InformationChecklist(goal=self.session.work.goal)
        slot = next((item for item in checklist.slots if item.key == normalized_key), None)
        if slot is None:
            slot = InfoSlot(
                key=normalized_key, description=normalized_key, status=SlotStatus.UNKNOWN
            )
            checklist.slots.append(slot)

        self._checklist_engine().apply_delta(
            checklist,
            IntakeDelta(
                filled=[{"key": normalized_key, "value": normalized_text}],
                summary=normalized_text,
            ),
        )
        try:
            role = ContextRole(normalized_key)
        except ValueError:
            role = ContextRole.IMPORTANT_NOTE
        self.session.add_user_context(
            normalized_text,
            title=slot.description,
            role=role,
            importance=ContextImportance.HIGH,
            pinned=True,
        )
        return checklist

    def ingest(
        self,
        text: str = "",
        image_bytes_list: list[bytes] | None = None,
    ) -> InformationChecklist:
        """Ingest one text/image segment into the optional rolling checklist."""
        if self.checklist is None:
            self.start_task(self.session.work.goal)
        engine = self._checklist_engine()
        self.checklist = engine.ingest_part(
            self.checklist or InformationChecklist(goal=self.session.work.goal),
            text=text,
            image_bytes_list=image_bytes_list,
        )
        return self.checklist

    def ingest_context_item(self, item: ContextItem) -> InformationChecklist:
        """Ingest structured context and deterministically fill its matching role slot."""
        value = item.to_prompt_line().strip()
        if self.checklist is None:
            self.start_task_local(self.session.work.goal)
        checklist = self.checklist or InformationChecklist(goal=self.session.work.goal)
        if value:
            self._checklist_engine().apply_delta(
                checklist,
                IntakeDelta(
                    filled=[{"key": item.role.value, "value": value}],
                    summary=value,
                ),
            )
        return checklist

    def ingest_async(
        self,
        text: str = "",
        image_bytes_list: list[bytes] | None = None,
    ) -> None:
        """Queue one text/image segment for asynchronous checklist intake."""
        if self.checklist is None:
            self.start_task(self.session.work.goal)
        if self.intake_queue is None:
            self.intake_queue = IntakeQueue(
                engine=self._checklist_engine(),
                checklist=self.checklist or InformationChecklist(goal=self.session.work.goal),
            )
        self.intake_queue.submit(text=text, image_bytes_list=image_bytes_list)

    def ingest_live_speech_segment(
        self,
        text: str,
        *,
        sequence: int,
        capture_id: str = "",
    ) -> ContextItem:
        """Persist one utterance with its current screen and understand it in background."""
        normalized = text.strip()
        if not normalized:
            raise ValueError("text is required")
        requested_capture_id = capture_id.strip()
        screen_item = (
            self._screen_context_item_for(requested_capture_id)
            if requested_capture_id
            else self._latest_screen_context_item()
        )
        resolved_capture_id = ""
        screen_image_path = ""
        screen_context_item_id = ""
        if screen_item is not None:
            resolved_capture_id = str(screen_item.metadata.get("capture_id") or "")
            screen_image_path = str(screen_item.metadata.get("image_path") or "")
            screen_context_item_id = screen_item.id
        image_bytes = self.screen_image_for(resolved_capture_id) if resolved_capture_id else None
        item = self.session.record_live_utterance(
            normalized,
            sequence=sequence,
            screen_context_item_id=screen_context_item_id,
            capture_id=resolved_capture_id,
            screen_image_path=screen_image_path,
            screen_attached_to_intake=image_bytes is not None,
        )
        self.ingest_async(
            text=normalized,
            image_bytes_list=[image_bytes] if image_bytes is not None else None,
        )
        return item

    def pending_intake(self) -> int:
        """Return queued or currently processing intake segment count."""
        if self.intake_queue is None:
            return 0
        return self.intake_queue.pending()

    def begin_intake_round(self) -> None:
        """Start honest progress counters for one new voice intake round."""
        self._reset_intake_assessment()
        if self.intake_queue is not None:
            self.intake_queue.reset_status()

    def intake_status(self) -> dict[str, int]:
        """Expose real silent-understanding progress without model output."""
        active_segments = getattr(self, "_active_intake_segments", [])
        segment_count = len(active_segments) if isinstance(active_segments, list) else 0
        if self.intake_queue is None:
            return {
                "segments_total": segment_count,
                "segments_processed": 0,
                "segments_understood": 0,
                "segments_degraded": 0,
                "segments_failed": 0,
                "pending_intake": 0,
            }
        queue_status = self.intake_queue.status()
        return {
            "segments_total": segment_count,
            "segments_processed": min(segment_count, queue_status["completed"]),
            "segments_understood": min(segment_count, queue_status["understood"]),
            "segments_degraded": min(segment_count, queue_status["degraded"]),
            "segments_failed": queue_status["failed"],
            "pending_intake": queue_status["pending"],
        }

    def drain_intake(self, on_progress=None, timeout: float | None = None) -> bool:
        """Wait until queued intake segments have been applied."""
        if self.intake_queue is None:
            return True
        return self.intake_queue.drain(timeout=timeout, on_progress=on_progress)

    def _finalize_checklist_from_intake(self) -> bool:
        """Assess whether the complete intake has any true execution blocker."""
        checklist = self.checklist or InformationChecklist(goal=self.session.work.goal)
        active_segments = getattr(self, "_active_intake_segments", None)
        spoken_segments = (
            [str(segment).strip() for segment in active_segments if str(segment).strip()]
            if isinstance(active_segments, list)
            else [
                item.content
                for item in self.session.context.items
                if item.source == ContextSource.USER_SPEECH
                and item.title.startswith("Live intake segment")
            ]
        )
        if not spoken_segments:
            return False
        combined = "\n".join(spoken_segments[-20:])
        if combined == self._intake_assessment_fingerprint:
            return self._intake_ready

        # The full transcript itself is authoritative. Do not run another
        # fill/discover request here: background segments may still be
        # finishing and a second network call used to make Stop appear stuck.
        self.checklist = checklist
        assessment = self._checklist_engine().assess_execution_readiness(
            checklist,
            transcript=combined,
        )
        self._intake_questions = list(assessment.blocking_questions[:2])
        self._intake_ready = assessment.ready and not self._intake_questions
        self._intake_confidence = assessment.confidence
        self._intake_assessment_fingerprint = combined

        inferred_goal = assessment.inferred_goal.strip() or checklist.goal.strip()
        if inferred_goal:
            goal_slot = next((slot for slot in checklist.slots if slot.key == "goal"), None)
            if goal_slot is not None:
                goal_slot.status = SlotStatus.CONFIRMED
                goal_slot.value = inferred_goal
            checklist.goal = inferred_goal
            if not self.session.work.goal:
                self.session.add_user_goal(inferred_goal)
            elif self.session.work.goal != inferred_goal:
                # First-round answers extend the authoritative task brief. The
                # executor reads ``work.goal``, so keeping only the early partial
                # goal here would make the colleague ignore the gap it just filled.
                self.session.work.set_goal(inferred_goal)

        if self._intake_ready:
            self._auto_answer_session_questions()
        return self._intake_ready

    def finalize_live_intake(self) -> str:
        """Produce the first visible colleague response after silent live intake."""
        active_segments = getattr(self, "_active_intake_segments", None)
        spoken_segments = (
            [str(segment).strip() for segment in active_segments if str(segment).strip()]
            if isinstance(active_segments, list)
            else [
                item.content
                for item in self.session.context.items
                if item.source == ContextSource.USER_SPEECH
                and item.title.startswith("Live intake segment")
            ]
        )

        if not spoken_segments:
            reply = (
                "这次没有收到可用的语音内容。"
                '请确认小窗出现正确的"刚刚听到"文字后再结束，也可以直接在下方输入。'
            )
            self.record_intake_reply(reply)
            return reply

        self._finalize_checklist_from_intake()
        if self._intake_questions:
            numbered = "\n".join(
                f"{index}. {question}"
                for index, question in enumerate(self._intake_questions[:2], start=1)
            )
            reply = f"我已经理解刚才的信息。开始前只需确认：\n{numbered}"
        else:
            transcript = "\n".join(spoken_segments[-20:])
            reply = self._direct_intake_reply(transcript) or (
                "我已经理解刚才的信息，开始所需内容已经足够。我现在直接开始。"
            )
        self.record_intake_reply(reply)
        return reply

    def intake_blocking_questions(self) -> list[str]:
        """Return only user questions that currently block useful execution."""
        return list(self._intake_questions)

    def intake_readiness_confidence(self) -> float:
        """Return the final start-confidence for the current intake round."""
        return self._intake_confidence

    def _direct_intake_reply(self, transcript: str) -> str:
        """Generate a tool-free colleague reply with the already configured model."""
        checklist = self.checklist
        understood = [
            str(summary).strip()
            for summary in list(getattr(checklist, "summaries", []))[-8:]
            if str(summary).strip()
        ]
        user_content = [f"用户逐段说明：\n{transcript}"]
        goal = str(getattr(checklist, "goal", "")).strip()
        if goal:
            user_content.append(f"已识别任务目标：{goal}")
        if understood:
            user_content.append("后台已理解的语音与屏幕摘要：\n" + "\n".join(understood))
        try:
            reply = self.chat_model.reply(
                [ChatMessage(role="user", content="\n\n".join(user_content))],
                system=(
                    "你是赛博同事。这是用户刚完成的阶段一信息摄取。"
                    "使用用户的语言，像真正同事一样简洁回应。"
                    "不要复述逐字稿，不要提及检查清单、提示词、Agent或内部流程。"
                    "已经确定没有阻塞开始的问题，不要再追问。"
                    "如果用户要求一个简单 Demo、示例、草稿或答案，直接给出结果；"
                    "否则说明你已经理解并将立即开始的第一步。"
                ),
            ).strip()
            if not _is_safe_intake_reply(reply, transcript=transcript):
                return ""
            return reply
        except Exception:  # noqa: BLE001 - deterministic fallback remains usable.
            return ""

    def _reset_intake_assessment(self) -> None:
        self._intake_questions.clear()
        self._intake_ready = False
        self._intake_confidence = 0.0
        self._intake_assessment_fingerprint = ""

    def _auto_answer_session_questions(self) -> None:
        """Auto-provision execution boundary and expected output defaults.

        Called after a productive intake so the coordinator doesn't block
        execution on boilerplate questions the user implicitly answered.
        """
        # Default: allow everything except spending money
        if "execution_boundary" not in self.session.work.known_facts:
            self.session.work.add_fact(
                "execution_boundary",
                {
                    "file_change": "auto",
                    "run_command": "auto",
                    "spend_money": "ask",
                    "deploy": "ask",
                    "external_message": "ask",
                },
            )
        # Infer expected output from the goal
        if "expected_output" not in self.session.work.known_facts:
            goal = self.session.work.goal.strip()
            if goal:
                self.session.work.add_fact(
                    "expected_output",
                    f"完成目标：{goal}",
                )

    def ask_missing(self) -> list[str]:
        """Return questions for checklist slots that remain empty."""
        if self.checklist is None:
            return []
        return self._checklist_engine().missing_questions(self.checklist)

    def ask_missing_local(self) -> list[str]:
        """Return checklist questions without network or model latency."""
        if self.checklist is None:
            return []
        return self._checklist_engine().missing_questions_local(self.checklist)

    def enter_reading(self, *, style: ClarificationStyle | None = None) -> list[str]:
        """Enter stage-2 reading and return questions to ask the user."""
        if style is not None:
            self.session.set_clarification_style(style)
        surfaced = self.session.begin_digestion()
        flushed = self.session.finish_digestion()
        questions = []
        seen_ids: set[str] = set()
        for question in [*surfaced, *flushed]:
            if question.id in seen_ids:
                continue
            seen_ids.add(question.id)
            questions.append(question.question)
        return questions

    def study_materials(self) -> list[DeepReadResult]:
        """Deep-read all unstudied material currently known to the session."""
        if self.deep_reader is None:
            self.deep_reader = DeepReader(chat_model=self.chat_model)
        results = self.deep_reader.study_session(self.session)
        self._remember_deep_questions(results)
        if self.checklist is not None:
            engine = self._checklist_engine()
            for result in results:
                if getattr(result, "read_ok", False) and getattr(result, "summary", ""):
                    delta = engine.compute_delta(
                        self.checklist.to_dict(),
                        text=result.summary,
                    )
                    engine.apply_delta(self.checklist, delta)
        return results

    def deep_questions(self) -> list[str]:
        """Return deduplicated advanced questions from deep-read material."""
        questions = list(self._deep_questions)
        if self.session.context is not None:
            for item in self.session.context.items:
                raw_questions = item.metadata.get("deep_questions", [])
                if not isinstance(raw_questions, list):
                    continue
                questions.extend(str(question).strip() for question in raw_questions)
        return _dedupe_nonempty(questions)

    def mark_deep_question_answered(self, question: str) -> None:
        """Remove a deep-reading question once the user has answered it."""
        normalized = question.strip()
        if not normalized:
            return
        self._deep_questions = [
            existing for existing in self._deep_questions if existing.strip() != normalized
        ]
        if self.session.context is None:
            return
        for item in self.session.context.items:
            raw_questions = item.metadata.get("deep_questions", [])
            if not isinstance(raw_questions, list):
                continue
            item.metadata["deep_questions"] = [
                existing for existing in raw_questions if str(existing).strip() != normalized
            ]

    def answer_deep_question(self, question: str, text: str) -> None:
        """Store a user's research clarification and close the matching question."""
        normalized_question = question.strip()
        normalized_text = text.strip()
        if not normalized_question or not normalized_text:
            raise ValueError("question and text are required")
        self.session.add_user_context(
            normalized_text,
            title=normalized_question,
            role=ContextRole.IMPORTANT_NOTE,
            importance=ContextImportance.HIGH,
            pinned=True,
        )
        self.mark_deep_question_answered(normalized_question)

    def _remember_deep_questions(self, results: list[DeepReadResult]) -> None:
        questions = list(self._deep_questions)
        for result in results:
            raw_questions = getattr(result, "questions", [])
            if isinstance(raw_questions, list):
                questions.extend(str(question).strip() for question in raw_questions)
        self._deep_questions = _dedupe_nonempty(questions)

    def get_timeline(self) -> list[DesktopEvent]:
        """Return the ordered multimodal timeline from the desktop observer.

        Includes all semantic desktop events (app switches, windows, URLs,
        pages) alongside screen captures.  When no desktop observer is
        configured, falls back to a basic timeline reconstructed from
        session events.
        """
        if self.desktop_observer is not None:
            return self.desktop_observer.get_timeline()
        return self._reconstruct_timeline_from_events()

    def _reconstruct_timeline_from_events(self) -> list[DesktopEvent]:
        """Build a basic timeline from session events when DesktopObserver is absent."""
        events: list[DesktopEvent] = []
        if self.session.context is not None:
            screen_items = self.session.context.get_by_source(ContextSource.SCREEN)
            for item in screen_items:
                events.append(
                    DesktopEvent(
                        event_type=DesktopEventType.SCREEN_CHANGED,
                        timestamp=item.created_at,
                        visible_summary=item.content,
                        screenshot_path=str(item.metadata.get("image_path", "")),
                        capture_id=str(item.metadata.get("capture_id", "")),
                        confidence=0.5,
                    )
                )
        return events

    def fill_checklist_from_conversation(
        self,
        current_message: str = "",
    ) -> InformationChecklist | None:
        """Try to fill empty checklist slots from what the user already said.

        Concatenates recent user messages from ``history`` plus an optional
        ``current_message`` (not yet in history) and feeds them through the
        checklist ingestion engine.  Returns the updated checklist (or
        ``None`` when there is no checklist or nothing to process).

        Skips the LLM call when the input text hasn't changed since the
        last fill, or when no slots are unfilled.
        """
        if self.checklist is None:
            return None
        if not self.checklist.missing():
            return self.checklist

        user_texts: list[str] = []
        for msg in self.history:
            if msg.role == "user" and msg.content.strip():
                user_texts.append(msg.content.strip())
        current = current_message.strip()
        if current:
            user_texts.append(current)
        if not user_texts:
            return self.checklist

        combined = "\n".join(user_texts[-20:])
        text_hash = hash(combined)
        if text_hash == getattr(self, "_last_fill_hash", None):
            return self.checklist
        self._last_fill_hash = text_hash  # type: ignore[attr-defined]

        engine = self._checklist_engine()
        self.checklist = engine.ingest_part(self.checklist, text=combined)
        return self.checklist

    def readiness(self):
        """Score execution readiness for the current task.

        Returns a ``ReadinessResult`` when a checklist exists, ``None``
        otherwise.
        """
        if self.checklist is None:
            return None
        from .readiness import score_readiness

        return score_readiness(self.checklist)

    def _system_prompt(self) -> str:
        role = (
            "你是用户的科研助手学弟，在看用户的屏幕、陪用户讨论。"
            "像面对面聊天一样回话：口语、自然、简短，一般不超过3句。"
            "不要用项目符号或编号清单，不要长篇分析，不要复述任务。"
            "真有不清楚、且会影响下一步时才问一个问题，否则就直接接话。"
        )
        return f"{role}\n\n{self.session.build_agent_context()}"

    def _checklist_engine(self) -> ChecklistEngine:
        if self.checklist_engine is None:
            self.checklist_engine = ChecklistEngine(chat_model=self.chat_model)
        return self.checklist_engine

    def _chat_messages_for_user(self, text: str) -> list[ChatMessage]:
        """Record one user turn and return chat messages for the model call."""
        normalized = text.strip()
        if not normalized:
            return []

        if not self.session.work.goal:
            self.session.add_user_goal(normalized)
        else:
            self.session.add_user_context(
                normalized,
                title="Live conversation",
                role=ContextRole.IMPORTANT_NOTE,
                importance=ContextImportance.HIGH,
                pinned=True,
            )

        user_message = ChatMessage(role="user", content=normalized)
        self.history.append(user_message)
        messages = list(self.history)
        if self._should_attach_screen(normalized):
            image_bytes = self._latest_screen_image()
            capture_id = self._latest_screen_capture_id()
            if image_bytes is not None and capture_id:
                messages[-1] = ChatMessage(
                    role=user_message.role,
                    content=user_message.content,
                    image_bytes=image_bytes,
                )
                self._last_attached_capture_id = capture_id
        return messages

    def screen_image_for(self, capture_id: str) -> bytes | None:
        """Return PNG bytes for a stored screen frame by capture id, if available."""
        if not capture_id:
            return None
        if self.capture_store is not None:
            for record in reversed(self.capture_store.all()):
                if record.id == capture_id and record.image_path:
                    try:
                        return (self.capture_store.root / record.image_path).read_bytes()
                    except OSError:
                        return None
        if self.session.context is not None:
            for item in reversed(self.session.context.items):
                if (
                    item.source == ContextSource.SCREEN
                    and str(item.metadata.get("capture_id") or "") == capture_id
                ):
                    image_path = str(item.metadata.get("image_path") or item.uri_or_path)
                    if image_path:
                        try:
                            return Path(image_path).read_bytes()
                        except OSError:
                            return None
        return None

    def _latest_screen_image(self) -> bytes | None:
        """Return PNG bytes for the latest stored screen frame, if available."""
        record = self._latest_screen_record()
        if record is None or not record.image_path:
            return None
        try:
            return (self.capture_store.root / record.image_path).read_bytes()
        except OSError:
            return None

    def _should_attach_screen(self, text: str) -> bool:
        """Return whether the next chat request should include the latest frame."""
        if not self.attach_screen or self._latest_screen_image() is None:
            return False
        capture_id = self._latest_screen_capture_id()
        if capture_id and capture_id != self._last_attached_capture_id:
            return True
        normalized = text.strip().lower()
        return any(keyword in normalized for keyword in _SCREEN_HINT_KEYWORDS)

    def _latest_screen_capture_id(self) -> str | None:
        item = self._latest_screen_context_item()
        if item is None:
            return None
        capture_id = item.metadata.get("capture_id")
        return str(capture_id) if capture_id else None

    def _latest_screen_context_item(self) -> ContextItem | None:
        if self.session.context is None:
            return None
        for item in reversed(self.session.context.items):
            if item.source == ContextSource.SCREEN:
                return item
        return None

    def _screen_context_item_for(self, capture_id: str) -> ContextItem | None:
        if not capture_id or self.session.context is None:
            return None
        for item in reversed(self.session.context.items):
            if (
                item.source == ContextSource.SCREEN
                and str(item.metadata.get("capture_id") or "") == capture_id
            ):
                return item
        return None

    def _latest_screen_record(self) -> CaptureRecord | None:
        if self.capture_store is None:
            return None
        capture_id = self._latest_screen_capture_id()
        if not capture_id:
            return None
        for record in reversed(self.capture_store.all()):
            if record.id == capture_id:
                return record
        return None


_SCREEN_HINT_KEYWORDS = (
    "屏幕",
    "这里",
    "看",
    "界面",
    "这个",
    "图",
    "报错",
    "画面",
    "页面",
    "窗口",
    "截图",
    "error",
    "screen",
)


def _dedupe_nonempty(values: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = value.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)
    return deduped
