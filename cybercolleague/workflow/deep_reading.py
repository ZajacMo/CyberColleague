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

from .information_checklist import _requirement_conflict_question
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
                        'Return JSON only: {"summary":"精读总结",'
                        '"blocking_questions":[{"question":"问题",'
                        '"reason":"为什么没有答案就无法继续",'
                        '"category":"cost|external_action|irreversible|credential|conflict|other",'
                        '"confidence":0.98,"answer_found_in_material":false}]}. '
                        "The summary should capture core claims, evidence, constraints, "
                        "risks, and actionable implications. A blocking question is NOT a topic "
                        "a careful reader merely finds interesting. Ask only when the user must "
                        "decide before useful work can continue: spending money, an external or "
                        "irreversible action, a missing secret only the user can provide, or two "
                        "authoritative requirements that conflict. If a tool, web research, the "
                        "material, or a reasonable reversible default can resolve it, do not ask. "
                        "Never ask what to read, what the material is for, or for optional style. "
                        "Return at most 2 blockers; normally return an empty list."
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
        questions = _blocking_questions_from_json(parsed, material_text=material_text)
        questions = _dedupe_questions(
            [*_deterministic_execution_blockers(goal, material_text), *questions]
        )[:2]
        if not summary:
            summary = _fallback_summary(item, material_text, read_result.note)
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


def _blocking_questions_from_json(data: dict[str, Any], *, material_text: str) -> list[str]:
    """Keep only explicit, unanswered execution blockers from deep analysis."""
    questions = data.get("blocking_questions", data.get("questions", []))
    if not isinstance(questions, list):
        return []
    normalized: list[str] = []
    allowed_categories = {
        "cost",
        "external_action",
        "irreversible",
        "credential",
        "conflict",
    }
    for raw in questions:
        if isinstance(raw, dict):
            if raw.get("answer_found_in_material") is True:
                continue
            category = str(raw.get("category", "")).strip().lower()
            if category not in allowed_categories:
                continue
            try:
                confidence = float(raw.get("confidence", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            if confidence < 0.85:
                continue
            question = str(raw.get("question", "")).strip()
        else:
            # Backwards compatibility for saved/test results produced before
            # blocker metadata was introduced. Keep only obvious safety
            # boundaries; a generic legacy "interesting question" is not a
            # reason to interrupt execution.
            question = str(raw).strip()
            if not _question_names_execution_boundary(question):
                continue
        if not question or _material_already_answers(question, material_text):
            continue
        normalized.append(question)
    return _dedupe_questions(normalized)[:2]


def _fallback_summary(item: ContextItem, text: str, note: str = "") -> str:
    basis = text or item.content or note or "没有可读取的材料正文。"
    basis = re.sub(r"\s+", " ", basis).strip()
    if len(basis) > 800:
        basis = basis[:800].rstrip() + "..."
    title = item.title or item.uri_or_path or item.id
    return f"{title}: {basis}"


def _deterministic_execution_blockers(goal: str, material_text: str) -> list[str]:
    """Detect safety boundaries that must survive model failure."""
    raw_combined = f"{goal}\n{material_text}"
    combined = raw_combined.lower()
    needs_compute = any(
        marker in combined
        for marker in (
            "跑实验",
            "训练模型",
            "复现实验",
            "复现",
            "预实验",
            "run experiment",
            "train model",
            "reproduce",
        )
    )
    paid_compute = _requires_paid_compute(goal, material_text)
    has_budget = _has_budget_or_no_spend(combined)
    blockers: list[str] = []
    if needs_compute and paid_compute and not has_budget:
        blockers.append(
            "继续实验需要使用付费算力。请确认可用平台和本次预算上限，超过上限我会停止。"
        )

    external_action = any(
        marker in combined
        for marker in (
            "发送给",
            "提交到",
            "上传到",
            "发布到",
            "部署到",
            "send to",
            "submit to",
            "upload to",
            "publish to",
            "deploy to",
        )
    )
    externally_authorized = any(
        marker in combined
        for marker in (
            "允许直接发送",
            "允许直接提交",
            "允许直接上传",
            "允许直接发布",
            "授权发送",
            "授权提交",
            "授权上传",
            "授权发布",
            "authorized to send",
            "authorized to submit",
            "authorized to publish",
        )
    )
    external_forbidden = any(
        marker in combined
        for marker in (
            "不要发送",
            "不能发送",
            "不要上传",
            "不要发布",
            "不要部署",
            "只准备本地",
            "只生成本地",
            "do not send",
            "do not submit",
            "do not publish",
            "local deliverable only",
        )
    )
    if external_action and not externally_authorized and not external_forbidden:
        blockers.append(
            "材料要求执行外部提交、发送或发布。请确认具体目标，并明确是否授权我实际执行；未授权前我只准备本地交付物。"
        )

    irreversible = any(
        marker in combined
        for marker in (
            "删除现有",
            "清空",
            "覆盖原",
            "生产环境",
            "delete existing",
            "remove all",
            "overwrite",
            "production environment",
        )
    )
    irreversible_authorized = any(
        marker in combined
        for marker in ("授权删除", "确认清空", "允许覆盖", "authorized to delete")
    )
    if irreversible and not irreversible_authorized:
        blockers.append("继续会删除、清空或覆盖现有内容。请确认准确对象，并明确授权该不可逆操作。")

    credential_required = any(
        marker in combined
        for marker in (
            "需要登录",
            "需要账号",
            "需要 api key",
            "需要密钥",
            "requires login",
            "requires credentials",
            "requires api key",
        )
    )
    if credential_required:
        blockers.append(
            "继续需要登录凭证或 API 密钥。请在应用的安全设置中完成配置，不要把密钥粘贴到对话里。"
        )

    conflict_question = _requirement_conflict_question(raw_combined)
    if conflict_question:
        blockers.append(conflict_question)
    elif any(marker in combined for marker in ("要求冲突", "相互矛盾", "requirements conflict")):
        blockers.append("材料中存在相互冲突的硬性要求。请确认应以哪一项为准。")
    return _dedupe_questions(blockers)[:2]


def _question_names_execution_boundary(question: str) -> bool:
    normalized = question.lower()
    return any(
        marker in normalized
        for marker in (
            "预算",
            "费用",
            "付费",
            "授权",
            "发送",
            "提交",
            "发布",
            "删除",
            "清空",
            "覆盖",
            "凭证",
            "密钥",
            "冲突",
            "矛盾",
            "budget",
            "cost",
            "authorize",
            "send",
            "submit",
            "publish",
            "delete",
            "credential",
            "api key",
            "conflict",
        )
    )


def _material_already_answers(question: str, material_text: str) -> bool:
    normalized = question.lower()
    material = material_text.lower()
    if any(marker in normalized for marker in ("预算", "费用", "budget", "cost")):
        return _has_budget_or_no_spend(material)
    return False


def _has_budget_or_no_spend(text: str) -> bool:
    """Recognize both a numeric cap and an explicit zero-cost boundary."""
    normalized = " ".join(text.lower().split())
    no_spend_markers = (
        "不要花钱",
        "不允许付费",
        "不能付费",
        "不付费",
        "零预算",
        "预算为零",
        "预算 0",
        "预算0",
        "免费方案",
        "只能在本地",
        "只能使用本地",
        "不要使用 autodl",
        "不要用 autodl",
        "不能使用 autodl",
        "不使用 autodl",
        "do not spend",
        "no paid",
        "zero budget",
        "local only",
        "do not use autodl",
    )
    if any(marker in normalized for marker in no_spend_markers):
        return True

    unknown_budget_markers = (
        "没有给出预算",
        "没有预算上限",
        "未给出预算",
        "未提供预算",
        "尚未给出预算",
        "预算未知",
        "预算待定",
        "预算还没确定",
        "预算尚未确定",
        "no budget provided",
        "budget is unknown",
        "budget not decided",
    )
    clauses = re.split(r"[\n。！？!?；;]", normalized)
    for clause in clauses:
        if not clause.strip() or any(marker in clause for marker in unknown_budget_markers):
            continue
        if re.search(
            r"(?:预算|费用|花费|budget|cost).{0,20}(?:\d+(?:\.\d+)?|免费|free)"
            r"|(?:不超过|最多|上限)\s*(?:人民币|rmb|¥|￥|\$)?\s*\d+",
            clause,
        ):
            return True
    return False


def _requires_paid_compute(goal: str, material_text: str) -> bool:
    """Distinguish a required paid resource from an optional fallback mention."""
    paid_markers = ("autodl", "租 gpu", "租用gpu", "付费算力", "paid gpu", "cloud gpu")
    required_markers = (
        "需要",
        "必须",
        "要求",
        "默认使用",
        "默认采用",
        "应当使用",
        "只能使用",
        "请使用",
        "请租用",
        "requires",
        "required",
        "must",
        "mandatory",
        "defaults to",
    )
    excluded_markers = (
        "可以考虑",
        "可考虑",
        "可选",
        "如果需要",
        "如有需要",
        "不得",
        "不能",
        "不允许",
        "没有授权",
        "may consider",
        "optional",
        "must not",
        "not authorized",
    )

    goal_normalized = " ".join(goal.lower().split())
    if any(marker in goal_normalized for marker in paid_markers) and any(
        marker in goal_normalized
        for marker in ("使用", "租用", "启动", "请", "use", "rent", "start")
    ):
        return True

    material_normalized = material_text.lower()
    clauses = re.split(r"[\n。！？!?；;]", material_normalized)
    for clause in clauses:
        if not any(marker in clause for marker in paid_markers):
            continue
        if any(marker in clause for marker in excluded_markers):
            continue
        if any(marker in clause for marker in required_markers):
            return True
    return False


def _dedupe_questions(questions: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for question in questions:
        normalized = " ".join(question.split()).strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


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
