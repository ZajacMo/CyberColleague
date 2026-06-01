"""Tests for stage-2 digestion: deferred, batched clarification."""

from __future__ import annotations

from cybercolleague.context import ContextSource, IntakeDepth
from cybercolleague.workflow import (
    ClarificationStyle,
    DigestionQueue,
    WorkflowSession,
    generate_digestion_questions,
    should_flush_queue,
    should_surface_now,
)
from cybercolleague.workflow.clarification import (
    ClarificationQuestion,
    InterruptCost,
)
from cybercolleague.workflow.state import TaskStatus


def _question(qid: str, *, cost: InterruptCost = InterruptCost.MEDIUM, required: bool = False):
    return ClarificationQuestion(
        id=qid,
        question=f"question {qid}?",
        reason="test",
        required=required,
        interrupt_cost=cost,
    )


def test_high_cost_question_always_surfaces_during_digestion():
    q = _question("spend", cost=InterruptCost.HIGH)
    assert should_surface_now(q, style=ClarificationStyle.DEFER, status=TaskStatus.DIGESTING)


def test_defer_style_holds_medium_question_while_digesting():
    q = _question("scope")
    assert not should_surface_now(q, style=ClarificationStyle.DEFER, status=TaskStatus.DIGESTING)


def test_interrupt_style_surfaces_even_while_digesting():
    q = _question("scope")
    assert should_surface_now(q, style=ClarificationStyle.INTERRUPT, status=TaskStatus.DIGESTING)


def test_required_question_surfaces_outside_digestion():
    q = _question("goal", required=True)
    assert should_surface_now(q, style=ClarificationStyle.DEFER, status=TaskStatus.UNDERSTANDING)


def test_queue_dedupes_and_clears():
    queue = DigestionQueue()
    assert queue.enqueue(_question("a"))
    assert not queue.enqueue(_question("a"))
    assert queue.enqueue(_question("b"))
    assert [q.id for q in queue.clear()] == ["a", "b"]
    assert queue.is_empty()


def test_flush_on_reading_finished():
    queue = DigestionQueue(style=ClarificationStyle.DEFER)
    queue.enqueue(_question("a"))
    assert should_flush_queue(queue, reading_finished=True)
    assert not should_flush_queue(queue, reading_finished=False)


def test_balanced_flushes_at_threshold():
    queue = DigestionQueue(style=ClarificationStyle.BALANCED, flush_threshold=2)
    queue.enqueue(_question("a"))
    assert not should_flush_queue(queue, reading_finished=False)
    queue.enqueue(_question("b"))
    assert should_flush_queue(queue, reading_finished=False)


def test_empty_queue_never_flushes():
    queue = DigestionQueue()
    assert not should_flush_queue(queue, reading_finished=True, user_prompted=True)


def test_session_defers_then_flushes_in_one_batch():
    session = WorkflowSession()
    session.add_user_goal("把实验代码跑通并出结果")
    session.begin_digestion()
    assert session.work.status == TaskStatus.DIGESTING

    surfaced_a = session.raise_question(_question("a"))
    surfaced_b = session.raise_question(_question("b"))
    assert surfaced_a is False
    assert surfaced_b is False
    # nothing surfaced yet => user was not interrupted mid-reading
    assert session.work.open_questions == []

    flushed = session.finish_digestion()
    flushed_ids = {q.id for q in flushed}
    assert flushed_ids == {"a", "b"}
    assert session.work.status == TaskStatus.NEEDS_CLARIFICATION
    assert session.digestion.is_empty()


def test_session_high_cost_breaks_through_immediately():
    session = WorkflowSession()
    session.add_user_goal("租卡跑训练")
    session.begin_digestion()

    surfaced = session.raise_question(_question("rent_gpu", cost=InterruptCost.HIGH))
    assert surfaced is True
    assert any("rent_gpu" in q or "question rent_gpu" in q for q in session.work.open_questions)


def test_finish_digestion_with_no_questions_advances_to_ready():
    session = WorkflowSession()
    session.add_user_goal("整理一下笔记")
    session.begin_digestion()
    flushed = session.finish_digestion()
    assert flushed == []
    assert session.work.status == TaskStatus.READY_TO_ACT


def test_glanced_material_generates_question_during_digestion():
    session = WorkflowSession()
    session.add_user_goal("跑通论文里的实验")
    session.add_reference(
        content="主实验脚本",
        source=ContextSource.CODE,
        title="train.py",
        uri_or_path="/proj/train.py",
    )
    # Brought in during the talk => glanced, not yet studied.
    item = session.context.items[-1]
    assert item.depth == IntakeDepth.GLANCED
    assert session.context.get_unstudied_material()

    surfaced = session.begin_digestion()
    # DEFER style: medium-cost question is queued, not surfaced.
    assert surfaced == []
    assert session.digestion.queued_ids == [f"deep_read_{item.id}"]
    # After self-reading, the material is marked studied.
    assert item.depth == IntakeDepth.STUDIED
    assert session.context.get_unstudied_material() == []


def test_generate_digestion_questions_skips_explained_material():
    session = WorkflowSession()
    session.add_user_goal("分析数据")
    session.add_reference(
        content="结果表",
        source=ContextSource.DATASET,
        title="results.csv",
        uri_or_path="/proj/results.csv",
    )
    item = session.context.items[-1]
    item.metadata["role_explanation"] = "这是最终结果，只需读取"
    item.role = session.context.items[0].role  # any non-REFERENCE role
    assert generate_digestion_questions([item]) == []


def test_two_layer_intake_reflected_in_loop_progress():
    from cybercolleague.workflow.loop import build_loop_progress

    session = WorkflowSession()
    session.add_user_goal("读论文")
    session.add_reference(
        content="论文",
        source=ContextSource.PDF,
        title="paper.pdf",
        uri_or_path="/proj/paper.pdf",
    )
    progress = build_loop_progress(
        session.work, session.context.items, session.events.events
    )
    obs = next(s for s in progress["stages"] if s["name"] == "observation")
    assert obs["details"]["glanced_count"] == 1
    assert obs["details"]["studied_count"] == 0

    session.begin_digestion()
    progress = build_loop_progress(
        session.work, session.context.items, session.events.events
    )
    obs = next(s for s in progress["stages"] if s["name"] == "observation")
    assert obs["details"]["studied_count"] == 1


def test_clarification_style_persists_through_snapshot():
    from cybercolleague.workflow import (
        build_workflow_snapshot,
        restore_workflow_session,
    )

    session = WorkflowSession()
    session.set_clarification_style(ClarificationStyle.INTERRUPT)
    session.begin_digestion()
    session.digestion.enqueue(_question("a"))

    data = build_workflow_snapshot(session).to_dict()
    restored = restore_workflow_session(data)
    assert restored.digestion.style == ClarificationStyle.INTERRUPT
    assert restored.digestion.queued_ids == ["a"]
