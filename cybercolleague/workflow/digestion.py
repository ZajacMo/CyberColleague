"""Stage-2 digestion: defer clarifying questions while the assistant reads.

After the user's live explanation (stage 1), CyberColleague reads the shared
material on its own (stage 2). Questions that come up during this reading are
not surfaced one by one; they are queued and flushed together when reading
finishes, so the user is interrupted once instead of many times.

A small per-session ``ClarificationStyle`` makes this behaviour personal:
some users never want to be interrupted, some are happy to be asked anytime.
High-cost questions (spend, irreversible actions, hard blockers) always break
through the queue regardless of style.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from cybercolleague.context import ContextItem, ContextRole, ContextSource

from .clarification import AnswerType, ClarificationQuestion, InterruptCost
from .state import TaskStatus


class ClarificationStyle(Enum):
    """Per-user preference for how eagerly the assistant interrupts.

    - ``DEFER`` (default): hold questions during digestion, ask once at the end.
      Only high-cost questions break through immediately.
    - ``BALANCED``: hold low/medium questions, surface high-cost ones, and also
      flush once the queue reaches ``flush_threshold``.
    - ``INTERRUPT``: surface questions as soon as they appear (legacy behaviour
      for users who like to be asked anytime).
    """

    DEFER = "defer"
    BALANCED = "balanced"
    INTERRUPT = "interrupt"


DEFAULT_FLUSH_THRESHOLD = 3


@dataclass
class DigestionQueue:
    """A holding area for clarifying questions raised while reading material.

    The queue stores the full questions in arrival order and de-duplicates by
    id, so the same question raised twice during a long read is only asked
    once. It owns no clock and no event log; flushing is decided by the policy
    functions below and applied by the workflow session.
    """

    style: ClarificationStyle = ClarificationStyle.DEFER
    flush_threshold: int = DEFAULT_FLUSH_THRESHOLD
    questions: list[ClarificationQuestion] = field(default_factory=list)

    @property
    def queued_ids(self) -> list[str]:
        """Return the ids of the held questions, in arrival order."""
        return [question.id for question in self.questions]

    def enqueue(self, question: ClarificationQuestion) -> bool:
        """Hold a question for later. Returns True if it was newly queued."""
        if any(held.id == question.id for held in self.questions):
            return False
        self.questions.append(question)
        return True

    def clear(self) -> list[ClarificationQuestion]:
        """Empty the queue and return the questions that were held."""
        drained = list(self.questions)
        self.questions.clear()
        return drained

    def is_empty(self) -> bool:
        """Return whether no questions are currently held."""
        return not self.questions

    def to_dict(self) -> dict:
        """Serialize the queue to a JSON-friendly dict."""
        return {
            "style": self.style.value,
            "flush_threshold": self.flush_threshold,
            "questions": [_question_to_dict(question) for question in self.questions],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DigestionQueue":
        """Restore a queue from a serialized dict."""
        return cls(
            style=ClarificationStyle(data.get("style", ClarificationStyle.DEFER.value)),
            flush_threshold=int(data.get("flush_threshold", DEFAULT_FLUSH_THRESHOLD)),
            questions=[_question_from_dict(item) for item in data.get("questions", [])],
        )


def _question_to_dict(question: ClarificationQuestion) -> dict:
    return {
        "id": question.id,
        "question": question.question,
        "reason": question.reason,
        "required": question.required,
        "answer_type": question.answer_type.value,
        "interrupt_cost": question.interrupt_cost.value,
    }


def _question_from_dict(data: dict) -> ClarificationQuestion:
    from .clarification import AnswerType

    return ClarificationQuestion(
        id=data["id"],
        question=data["question"],
        reason=data.get("reason", ""),
        required=data.get("required", True),
        answer_type=AnswerType(data.get("answer_type", AnswerType.FREE_TEXT.value)),
        interrupt_cost=InterruptCost(data.get("interrupt_cost", InterruptCost.MEDIUM.value)),
    )


def is_high_cost(question: ClarificationQuestion) -> bool:
    """Return whether a question is too important to defer."""
    return question.interrupt_cost == InterruptCost.HIGH


def should_surface_now(
    question: ClarificationQuestion,
    *,
    style: ClarificationStyle,
    status: TaskStatus,
) -> bool:
    """Decide whether a freshly raised question is asked now or queued.

    High-cost questions always surface. Otherwise the answer depends on the
    user's style and whether the assistant is currently digesting material.
    """
    if is_high_cost(question):
        return True
    if style == ClarificationStyle.INTERRUPT:
        return True
    if status != TaskStatus.DIGESTING:
        # Outside the reading phase there is nothing to batch against, so a
        # genuine blocker is surfaced rather than silently held forever.
        return question.required
    # During digestion, DEFER and BALANCED both hold non-high-cost questions.
    return False


def should_flush_queue(
    queue: DigestionQueue,
    *,
    reading_finished: bool,
    user_prompted: bool = False,
) -> bool:
    """Decide whether the held questions should be asked together now.

    Flushes when reading finishes, when the user explicitly asks for open
    questions, or (in BALANCED style) when the queue fills past its threshold.
    """
    if queue.is_empty():
        return False
    if reading_finished or user_prompted:
        return True
    if queue.style == ClarificationStyle.BALANCED:
        return len(queue.queued_ids) >= queue.flush_threshold
    return False


# --- Stage-2 question generation -------------------------------------------
#
# Heuristic, deterministic placeholders. These fire when material was only
# glanced during the live talk and a detail the assistant would need to act is
# still missing. They intentionally do not call an LLM yet; a richer generator
# can replace _generate_for_item once the model layer is wired in.

def _generate_for_item(item: ContextItem) -> ClarificationQuestion | None:
    """Build one clarifying question for a piece of glanced-but-unread material.

    Returns None when the glance already carries enough to act on.
    """
    label = item.title or item.uri_or_path or "这份材料"
    source = item.source

    if source == ContextSource.PDF:
        question = f"{label} 里我应该重点读哪一节或哪几页，还是整篇都要吃透？"
    elif source == ContextSource.CODE:
        question = f"{label} 是要我修改的代码，还是只作为参考来理解当前实现？"
    elif source == ContextSource.DATASET:
        question = f"{label} 主要要回答什么问题，或者我该先检查哪些字段？"
    elif source == ContextSource.SPREADSHEET:
        question = f"{label} 里哪些表格、数值或公式最关键？"
    elif source in {ContextSource.DOCUMENT, ContextSource.PRESENTATION, ContextSource.OBSIDIAN}:
        question = f"{label} 是任务要求、草稿内容，还是背景参考？"
    elif source == ContextSource.FILE:
        question = f"{label} 在这个任务里主要起什么作用？"
    elif source == ContextSource.SCREEN:
        question = f"我刚才看到的屏幕内容里，哪些部分是这个任务最关键的线索？"
    else:
        return None

    return ClarificationQuestion(
        id=f"deep_read_{item.id}",
        question=question,
        reason=f"Material {label!r} was only glanced during the talk; its role is needed before acting.",
        required=False,
        answer_type=AnswerType.FREE_TEXT,
        interrupt_cost=InterruptCost.MEDIUM,
    )


def generate_digestion_questions(items: list[ContextItem]) -> list[ClarificationQuestion]:
    """Generate clarifying questions from material read during digestion.

    One question per item that still lacks an explicit role or focus. Items the
    user already explained (role set, or a recorded role explanation) are
    skipped to avoid asking what is already known.
    """
    questions: list[ClarificationQuestion] = []
    for item in items:
        if item.role != ContextRole.REFERENCE and item.metadata.get("role_explanation"):
            continue
        question = _generate_for_item(item)
        if question is not None:
            questions.append(question)
    return questions
