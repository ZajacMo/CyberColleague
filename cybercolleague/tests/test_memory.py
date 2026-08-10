"""Tests for memory consolidation pipeline — stores and consolidator."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

import pytest

from cybercolleague.memory.consolidator import MemoryConfig, MemoryConsolidator
from cybercolleague.memory.stores import (
    ContactEntry,
    ContactStore,
    KnowledgeEntry,
    KnowledgeStore,
    TaskEntry,
    TaskStore,
    recall_all_text,
)


# ── KnowledgeStore ────────────────────────────────────────────────────


class TestKnowledgeStore:
    def test_add_and_retrieve(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        entry = store.add("User prefers Python", "Always use Python 3.12+", kind="preference")
        assert entry.knowledge_id
        assert entry.title == "User prefers Python"
        assert entry.kind == "preference"

    def test_add_and_get(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        entry = store.add("Fact 1", "Content 1")
        retrieved = store.get(entry.knowledge_id)
        assert retrieved is not None
        assert retrieved.title == "Fact 1"

    def test_get_missing_returns_none(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        assert store.get("nonexistent") is None

    def test_search_by_title(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        store.add("Python version", "Use 3.12", topics=["python"])
        store.add("React components", "Use function components", topics=["react"])
        results = store.search("python")
        assert len(results) == 1
        assert results[0].title == "Python version"

    def test_search_by_content(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        store.add("Deploy", "Deploy to Vercel with GitHub Actions")
        results = store.search("Vercel")
        assert len(results) == 1

    def test_list_active_excludes_invalidated(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        e1 = store.add("Keep", "Should stay")
        e2 = store.add("Remove", "Should go")
        store.invalidate(e2.knowledge_id)
        active = store.list_active()
        assert len(active) == 1
        assert active[0].knowledge_id == e1.knowledge_id

    def test_supersede_chain(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        old = store.add("Old fact", "Outdated content")
        new_entry = store.supersede(old.knowledge_id, "New fact", "Updated content")
        assert new_entry is not None
        assert len(new_entry.supersedes_ids) == 1
        assert new_entry.supersedes_ids[0] == old.knowledge_id

        old_retrieved = store.get(old.knowledge_id)
        assert old_retrieved is not None
        assert old_retrieved.status == "superseded"
        assert old_retrieved.superseded_by_id == new_entry.knowledge_id

    def test_update_fields(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        entry = store.add("Title", "Content", confidence=0.8)
        updated = store.update(entry.knowledge_id, confidence=1.0, title="New Title")
        assert updated is not None
        assert updated.confidence == 1.0
        assert updated.title == "New Title"

    def test_as_text_produces_markdown(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        store.add("Fact 1", "Content 1", kind="fact")
        text = store.as_text()
        assert "## 持久知识" in text
        assert "Fact 1" in text

    def test_list_by_topic(self, tmp_path: Path):
        store = KnowledgeStore(tmp_path / "knowledge.jsonl")
        store.add("A", "Content A", topics=["python", "testing"])
        store.add("B", "Content B", topics=["react"])
        results = store.list_by_topic("python")
        assert len(results) == 1
        assert results[0].title == "A"

    def test_for_task_isolation(self):
        store_a = KnowledgeStore.for_task("task-a")
        store_b = KnowledgeStore.for_task("task-b")
        assert store_a.path != store_b.path
        store_a.add("Only in A", "Content A")
        assert len(store_b.list_active()) == 0


# ── ContactStore ───────────────────────────────────────────────────────


class TestContactStore:
    def test_upsert_new_contact(self, tmp_path: Path):
        store = ContactStore(tmp_path / "contacts.jsonl")
        entry = store.upsert("Alice", role="Engineer", preferences=["Python"])
        assert entry.name == "Alice"
        assert entry.role == "Engineer"
        assert entry.preferences == ["Python"]

    def test_upsert_updates_existing(self, tmp_path: Path):
        store = ContactStore(tmp_path / "contacts.jsonl")
        store.upsert("Bob", role="Designer")
        updated = store.upsert("Bob", role="Senior Designer", notes="Promoted")
        assert updated.role == "Senior Designer"
        assert updated.notes == "Promoted"
        # Should still be only one Bob
        assert len(store.list_all()) == 1

    def test_list_all(self, tmp_path: Path):
        store = ContactStore(tmp_path / "contacts.jsonl")
        store.upsert("Alice")
        store.upsert("Bob")
        assert len(store.list_all()) == 2

    def test_as_text(self, tmp_path: Path):
        store = ContactStore(tmp_path / "contacts.jsonl")
        store.upsert("Alice", role="Engineer")
        text = store.as_text()
        assert "Alice" in text
        assert "Engineer" in text


# ── TaskStore ──────────────────────────────────────────────────────────


class TestTaskStore:
    def test_add_and_list_pending(self, tmp_path: Path):
        store = TaskStore(tmp_path / "tasks.jsonl")
        store.add("Submit report", schedule="tomorrow")
        pending = store.list_pending()
        assert len(pending) == 1
        assert pending[0].description == "Submit report"
        assert pending[0].schedule == "tomorrow"

    def test_mark_done(self, tmp_path: Path):
        store = TaskStore(tmp_path / "tasks.jsonl")
        entry = store.add("Do thing")
        assert len(store.list_pending()) == 1
        store.mark_done(entry.task_id)
        assert len(store.list_pending()) == 0

    def test_as_text_shows_pending(self, tmp_path: Path):
        store = TaskStore(tmp_path / "tasks.jsonl")
        store.add("Task 1")
        store.add("Task 2")
        text = store.as_text()
        assert "Task 1" in text
        assert "Task 2" in text


# ── recall_all_text ────────────────────────────────────────────────────


def test_recall_all_text_aggregates_stores():
    """recall_all_text gathers knowledge, contacts, and tasks into one block."""
    text = recall_all_text("test-recall-task")
    # Empty stores produce empty string
    assert isinstance(text, str)


# ── MemoryConsolidator ─────────────────────────────────────────────────


class TestMemoryConsolidator:
    def test_feed_accumulates_messages(self):
        consolidator = MemoryConsolidator(task_id="test-consolidator")
        consolidator.feed({"role": "user", "content": "Hello"})
        consolidator.feed({"role": "assistant", "content": "Hi there"})
        assert consolidator._message_count == 2

    def test_feed_skips_empty(self):
        consolidator = MemoryConsolidator(task_id="test-empty")
        consolidator.feed({"role": "user", "content": ""})
        consolidator.feed({"role": "user", "content": "   "})
        assert consolidator._message_count == 0

    def test_feed_skips_duplicates(self):
        consolidator = MemoryConsolidator(task_id="test-dup")
        consolidator.feed({"role": "user", "content": "Same message"})
        consolidator.feed({"role": "user", "content": "Same message"})
        assert consolidator._message_count == 1

    def test_should_consolidate_at_threshold(self):
        config = MemoryConfig(chunk_size=5)
        consolidator = MemoryConsolidator(task_id="test-threshold", config=config)
        for i in range(4):
            consolidator.feed({"role": "user", "content": f"msg {i}"})
        assert not consolidator.should_consolidate()
        consolidator.feed({"role": "user", "content": "msg 5"})
        assert consolidator.should_consolidate()

    def test_flush_without_llm_returns_zeros(self):
        consolidator = MemoryConsolidator(task_id="test-no-llm")
        consolidator.feed({"role": "user", "content": "Test"})
        result = asyncio.run(consolidator.flush())
        assert result == {"knowledge": 0, "contacts": 0, "tasks": 0}

    def test_flush_clears_buffer(self):
        consolidator = MemoryConsolidator(task_id="test-clear")
        consolidator.feed({"role": "user", "content": "msg"})
        asyncio.run(consolidator.flush())
        assert consolidator._message_count == 0

    @pytest.mark.asyncio
    async def test_flush_with_llm_extracts_knowledge(self, tmp_path: Path):
        async def fake_llm(prompt: str) -> str:
            return """```json
{"knowledge": [{"title": "User likes Python", "content": "Prefers Python for all projects", "kind": "preference", "topics": ["python"], "confidence": 0.95}], "contacts": [], "tasks": []}
```"""

        config = MemoryConfig(chunk_size=2, knowledge=True, contacts=False, tasks=False)
        consolidator = MemoryConsolidator(
            task_id="test-extract", llm_call=fake_llm, config=config
        )
        consolidator.feed({"role": "user", "content": "I always use Python"})
        consolidator.feed({"role": "assistant", "content": "Noted, Python it is"})
        result = await consolidator.flush()
        assert result["knowledge"] == 1
        assert result["contacts"] == 0
        assert result["tasks"] == 0

    @pytest.mark.asyncio
    async def test_flush_with_llm_extracts_all_types(self):
        async def fake_llm(prompt: str) -> str:
            return """{"knowledge": [{"title": "API choice", "content": "Use REST", "kind": "decision", "topics": ["api"], "confidence": 0.9}], "contacts": [{"name": "Alice", "role": "PM", "preferences": ["async comms"], "notes": "Prefers Slack"}], "tasks": [{"description": "Set up CI", "schedule": "this week", "repeat": "", "trigger": ""}]}"""

        config = MemoryConfig(chunk_size=2, knowledge=True, contacts=True, tasks=True)
        consolidator = MemoryConsolidator(task_id="test-all", llm_call=fake_llm, config=config)
        consolidator.feed({"role": "user", "content": "Let's use REST, Alice is PM"})
        consolidator.feed({"role": "assistant", "content": "I'll set up CI this week"})
        result = await consolidator.flush()
        assert result["knowledge"] == 1
        assert result["contacts"] == 1
        assert result["tasks"] == 1

    def test_parse_extraction_strips_markdown(self):
        raw = '```json\n{"knowledge": [], "contacts": [], "tasks": []}\n```'
        result = MemoryConsolidator._parse_extraction(raw)
        assert result == {"knowledge": [], "contacts": [], "tasks": []}

    def test_parse_extraction_handles_plain_json(self):
        raw = '{"knowledge": [{"title": "X"}], "contacts": [], "tasks": []}'
        result = MemoryConsolidator._parse_extraction(raw)
        assert len(result["knowledge"]) == 1

    def test_parse_extraction_returns_empty_on_garbage(self):
        assert MemoryConsolidator._parse_extraction("not json at all") == {}

    def test_render_transcript_formats_messages(self):
        consolidator = MemoryConsolidator(task_id="test-render")
        consolidator.feed({"role": "user", "content": "Hello"})
        consolidator.feed({"role": "assistant", "content": "Hi"})
        transcript = consolidator._render_transcript()
        assert "user:" in transcript or "Hello" in transcript
