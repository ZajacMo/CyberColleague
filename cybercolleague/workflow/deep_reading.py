"""Stage-2 deep reading over referenced workspace material."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from cybercolleague.agent import ChatMessage, ChatModel, default_chat_model
from cybercolleague.context import (
    WORK_MATERIAL_SOURCES,
    ContextEventActor,
    ContextEventType,
    ContextImportance,
    ContextItem,
    ContextSource,
    read_material,
)

from .session import WorkflowSession


@dataclass
class DeepReadResult:
    """Deep-reading output for one context item."""

    item_id: str
    title: str
    summary: str
    questions: list[str]
    read_ok: bool
    source: str = ""
    uri_or_path: str = ""
    read_note: str = ""
    evidence_excerpt: str = ""
    analysis_ok: bool = True


@dataclass
class DeepReader:
    """Stage-2: read GLANCED work material in full, summarize, raise deeper questions."""

    chat_model: ChatModel = field(default_factory=default_chat_model)
    vision_model: Any = None

    def study_item(self, item: ContextItem, *, goal: str = "") -> DeepReadResult:
        """Read one material item and produce a deep summary plus advanced questions."""
        read_result = read_material(item, vision_model=self.vision_model)
        material_text = read_result.text if read_result.ok else item.content
        material_text = material_text.strip()

        reply = self._reply(
            [
                ChatMessage(
                    role="user",
                    content=(
                        f"Task goal:\n{goal or '[unknown]'}\n\n"
                        "Material metadata:\n"
                        f"- id: {item.id}\n"
                        f"- title: {item.title or item.uri_or_path or item.id}\n"
                        f"- source: {item.source.value}\n"
                        f"- uri_or_path: {item.uri_or_path or '[none]'}\n"
                        f"- read_note: {read_result.note or '[none]'}\n\n"
                        "Material full text or best available fallback:\n"
                        f"{material_text or item.content or '[no text available]'}\n\n"
                        "Return JSON only: {\"summary\":\"精读总结\","
                        "\"questions\":[\"进阶问题1\",\"进阶问题2\"]}. "
                        "The summary should capture core claims, evidence, constraints, "
                        "risks, and actionable implications. Questions should be specific "
                        "follow-ups that a careful reader would ask after understanding it."
                    ),
                )
            ],
            system=(
                "You deeply read work material for a collaborator. Return valid JSON only. "
                "Use the user's language when possible."
            ),
        )
        parsed = _parse_json_block(reply)
        summary = str(parsed.get("summary", "")).strip()
        analysis_ok = bool(summary)
        questions = _questions_from_json(parsed)
        if not summary:
            summary = _fallback_summary(item, material_text, read_result.note)
        if not questions:
            questions = [_fallback_question(item)]
        return DeepReadResult(
            item_id=item.id,
            title=item.title or item.uri_or_path or item.id,
            summary=summary,
            questions=questions,
            read_ok=read_result.ok,
            source=item.source.value,
            uri_or_path=item.uri_or_path,
            read_note=read_result.note,
            evidence_excerpt=_evidence_excerpt(material_text) if read_result.ok else "",
            analysis_ok=analysis_ok,
        )

    def study_session(self, session: WorkflowSession) -> list[DeepReadResult]:
        """Deep-read all unstudied session material and mark successfully read items."""
        items = _unstudied_material(session)
        results: list[DeepReadResult] = []
        for item in items:
            result = self.study_item(item, goal=session.work.goal)
            results.append(result)
            if result.read_ok:
                item.mark_studied()
            item.metadata["deep_read_attempted"] = True
            item.metadata["deep_read_ok"] = result.read_ok
            item.metadata["deep_read_note"] = result.read_note
            item.metadata["deep_evidence_excerpt"] = result.evidence_excerpt
            item.metadata["deep_analysis_ok"] = result.analysis_ok
            item.metadata["deep_summary"] = result.summary
            item.metadata["deep_questions"] = list(result.questions)
            if session.events is not None:
                session.events.record(
                    ContextEventType.CONTEXT_ITEM_ADDED,
                    f"Deep-read material: {result.title}",
                    actor=ContextEventActor.ASSISTANT,
                    source=item.source,
                    importance=ContextImportance.MEDIUM,
                    context_item_ids=[item.id],
                    resource_uri=item.uri_or_path,
                    payload={
                        "phase": "deep_reading",
                        "read_ok": result.read_ok,
                        "read_note": result.read_note,
                        "analysis_ok": result.analysis_ok,
                        "summary": result.summary,
                        "questions": result.questions,
                    },
                )
        return results

    def _reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        try:
            return self.chat_model.reply(messages, system=system).strip()
        except Exception:  # noqa: BLE001 - LLM availability must not break reading.
            return ""


def _unstudied_material(session: WorkflowSession) -> list[ContextItem]:
    if session.context is None:
        return []
    return [
        item
        for item in session.context.items
        if item.needs_deep_read() and _should_study_item(item)
    ]


def _should_study_item(item: ContextItem) -> bool:
    if item.source in WORK_MATERIAL_SOURCES:
        return True
    return item.source in {ContextSource.WEBPAGE, ContextSource.IMAGE} and bool(item.uri_or_path)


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


def _questions_from_json(data: dict[str, Any]) -> list[str]:
    questions = data.get("questions", [])
    if not isinstance(questions, list):
        return []
    return [
        str(question).strip()
        for question in questions
        if str(question).strip()
    ][:5]


def _fallback_summary(item: ContextItem, text: str, note: str = "") -> str:
    basis = text or item.content or note or "没有可读取的材料正文。"
    basis = re.sub(r"\s+", " ", basis).strip()
    if len(basis) > 800:
        basis = basis[:800].rstrip() + "..."
    title = item.title or item.uri_or_path or item.id
    return f"{title}: {basis}"


def _fallback_question(item: ContextItem) -> str:
    title = item.title or item.uri_or_path or "这个材料"
    return f"关于{title}，还有哪些关键假设、风险或下一步需要确认？"


def _evidence_excerpt(text: str, max_chars: int = 600) -> str:
    """Keep a compact source excerpt so users can inspect what a finding used."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars].rstrip() + "..."


__all__ = [
    "DeepReadResult",
    "DeepReader",
]
