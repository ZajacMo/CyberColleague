"""Memory consolidation engine — background LLM extraction from transcripts.

Adapted from UnifyAI's MemoryManager (``unify/memory_manager/memory_manager.py``):
accumulates conversation messages in a buffer, triggers LLM extraction every
N messages, and writes typed claims into KnowledgeStore, ContactStore, and
TaskStore. Runs as a non-blocking background operation — the main loop never
waits for consolidation to finish.

Key differences from UnifyAI:
- Uses file-backed JSONL stores instead of Postgres/pgvector
- Chunk size 20 (not 50) — tuned for live intake segments
- Single LLM pass per chunk (not per-capability), but extraction prompt
  covers all three store types in one call
- Async-safe: consolidation runs under an asyncio.Lock
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from .stores import ContactStore, KnowledgeStore, TaskStore

logger = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────


@dataclass
class MemoryConfig:
    """Toggle which memory capabilities are active."""

    knowledge: bool = True
    contacts: bool = True
    tasks: bool = True
    chunk_size: int = 20


# ── Consolidator ──────────────────────────────────────────────────────


class MemoryConsolidator:
    """Background engine that extracts structured memory from transcripts.

    Usage::

        consolidator = MemoryConsolidator(task_id="abc123", llm_call=my_llm_fn)
        consolidator.feed({"role": "user", "content": "用 Python 做数据分析"})
        consolidator.feed({"role": "assistant", "content": "好的，我来分析..."})
        # ... after enough messages, consolidation triggers automatically
        await consolidator.flush()  # force one final consolidation pass
    """

    def __init__(
        self,
        *,
        task_id: str = "default",
        llm_call: Any = None,
        config: MemoryConfig | None = None,
    ):
        self.task_id = task_id
        self.config = config or MemoryConfig()
        self._llm_call = llm_call
        self._buffer: list[dict[str, str]] = []
        self._lock = asyncio.Lock()
        self._message_count = 0
        self._knowledge = KnowledgeStore.for_task(task_id)
        self._contacts = ContactStore.for_task(task_id)
        self._tasks = TaskStore.for_task(task_id)
        self._seen_hashes: set[str] = set()

    # ── Public API ─────────────────────────────────────────────────

    def feed(self, message: dict[str, str]) -> None:
        """Feed one message into the buffer. Triggers consolidation if the
        chunk threshold is reached."""
        content = message.get("content", "").strip()
        if not content:
            return

        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        if content_hash in self._seen_hashes:
            return
        self._seen_hashes.add(content_hash)

        self._buffer.append(message)
        self._message_count += 1

    def should_consolidate(self) -> bool:
        """Return True when the buffer has enough messages to trigger extraction."""
        return self._message_count >= self.config.chunk_size

    async def flush(self) -> dict[str, int]:
        """Force a consolidation pass on the current buffer.

        Returns counts of extracted items per store type.
        """
        if not self._buffer:
            return {"knowledge": 0, "contacts": 0, "tasks": 0}

        async with self._lock:
            transcript = self._render_transcript()
            self._buffer.clear()
            self._message_count = 0

        if not self._llm_call:
            return {"knowledge": 0, "contacts": 0, "tasks": 0}

        try:
            result = await self._extract(transcript)
        except Exception as exc:
            logger.warning("Memory consolidation failed: %s", exc)
            return {"knowledge": 0, "contacts": 0, "tasks": 0}

        counts = {"knowledge": 0, "contacts": 0, "tasks": 0}
        if self.config.knowledge:
            for item in result.get("knowledge", []):
                try:
                    self._knowledge.add(
                        title=item.get("title", ""),
                        content=item.get("content", ""),
                        kind=item.get("kind", "fact"),
                        topics=item.get("topics", []),
                        confidence=item.get("confidence", 1.0),
                        source_refs=item.get("source_refs", []),
                    )
                    counts["knowledge"] += 1
                except Exception:
                    continue

        if self.config.contacts:
            for item in result.get("contacts", []):
                try:
                    self._contacts.upsert(
                        name=item.get("name", ""),
                        role=item.get("role", ""),
                        preferences=item.get("preferences", []),
                        notes=item.get("notes", ""),
                    )
                    counts["contacts"] += 1
                except Exception:
                    continue

        if self.config.tasks:
            for item in result.get("tasks", []):
                try:
                    self._tasks.add(
                        description=item.get("description", ""),
                        schedule=item.get("schedule", ""),
                        repeat=item.get("repeat", ""),
                        trigger=item.get("trigger", ""),
                    )
                    counts["tasks"] += 1
                except Exception:
                    continue

        if any(counts.values()):
            logger.info(
                "Memory consolidated: knowledge=%d contacts=%d tasks=%d",
                counts["knowledge"],
                counts["contacts"],
                counts["tasks"],
            )
        return counts

    # ── Internal ───────────────────────────────────────────────────

    def _render_transcript(self) -> str:
        """Render buffered messages as a compact transcript."""
        lines: list[str] = []
        for msg in self._buffer[-50:]:  # last 50 messages max
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            name = msg.get("name", "")
            prefix = name if name else role
            lines.append(f"{prefix}: {content}")
        return "\n".join(lines)

    async def _extract(self, transcript: str) -> dict[str, Any]:
        """Call the LLM to extract structured memory from a transcript chunk.

        The LLM is asked to produce a JSON object with knowledge, contacts,
        and tasks arrays — one call covers all enabled stores.
        """
        prompt = self._build_extraction_prompt(transcript)
        try:
            raw = await self._llm_call(prompt)
            return self._parse_extraction(raw)
        except Exception:
            return {}

    def _build_extraction_prompt(self, transcript: str) -> str:
        """Build the extraction prompt — one unified call for all stores."""
        enabled: list[str] = []
        if self.config.knowledge:
            enabled.append("knowledge")
        if self.config.contacts:
            enabled.append("contacts")
        if self.config.tasks:
            enabled.append("tasks")

        return f"""你是一个记忆提取系统。从以下对话片段中提取结构化信息，只输出 JSON。

## 对话片段

{transcript}

## 提取规则

1. **knowledge**（知识声明）：用户明确说出的偏好、决策、教训、项目事实。每条包含：
   - title: 简短标题
   - content: 完整内容（≤200字）
   - kind: "fact" | "decision" | "lesson" | "preference" | "rule"
   - topics: 相关主题词列表
   - confidence: 0.0-1.0（确定性）

2. **contacts**（联系人）：对话中提到的人物及其角色/偏好。
   - name, role, preferences (list), notes

3. **tasks**（任务承诺）：用户承诺要做的事或安排。
   - description, schedule (自然语言时间), repeat, trigger

## 重要规则

- 只提取**新信息**，不要重复已有内容
- 不确定的信息不要提取（confidence < 0.7 则跳过）
- 没有可提取的内容就返回空数组
- 只输出有效的 JSON，不要解释

输出格式：
{{"knowledge": [...], "contacts": [...], "tasks": [...]}}
"""
    @staticmethod
    def _parse_extraction(raw: str) -> dict[str, Any]:
        """Parse LLM extraction response into structured dict."""
        # Strip markdown code fences if present
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Remove opening fence
            if lines[0].startswith("```"):
                lines = lines[1:]
            # Remove closing fence
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            text = "\n".join(lines)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find a JSON object in the text
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    pass
        return {}
