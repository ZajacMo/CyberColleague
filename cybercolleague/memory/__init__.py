"""Memory consolidation pipeline — typed, queryable long-term memory.

Transfers UnifyAI's MemoryManager pattern: chunked transcript processing,
LLM-driven extraction into typed stores (knowledge, contacts, tasks), and
background consolidation that never blocks the main execution loop.

Replaces the stubbed Hermes built-in memory (``~/.hermes/memories/``) with
a live consolidation engine that runs after every intake finalize and
collaboration tick.
"""

from __future__ import annotations

from .consolidator import MemoryConsolidator, MemoryConfig
from .stores import ContactStore, KnowledgeStore, TaskStore

__all__ = [
    "ContactStore",
    "KnowledgeStore",
    "MemoryConfig",
    "MemoryConsolidator",
    "TaskStore",
]
