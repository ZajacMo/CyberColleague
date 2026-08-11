"""Acceptance tests for durable, long-running colleague work."""

from __future__ import annotations

import json

from cybercolleague.context import ContextEventType, ContextSource
from cybercolleague.workflow import (
    ClarificationQuestion,
    WorkflowSession,
    build_workflow_snapshot,
    restore_workflow_session,
)
from cybercolleague.workflow.state import TaskStatus


def test_fifty_step_task_survives_repeated_checkpoint_restore_without_rework() -> None:
    """A long task keeps completed work, remaining work, evidence, and decisions."""
    session = WorkflowSession()
    session.add_user_goal("完成端到端课程项目并交付 Word 报告")
    session.work.add_fact("expected_output", "桌面上的中文 Word 文档")
    session.work.add_fact("budget_limit", "20 元，超过就停止")
    steps = [f"步骤 {index:02d}" for index in range(1, 51)]
    session.work.replace_pending_steps(steps)

    for index, step in enumerate(steps[:30], start=1):
        session.record_tool_request(
            "local_worker",
            summary=step,
            correlation_id=f"step-{index}",
        )
        session.record_tool_result(
            "local_worker",
            summary=f"{step} 已产生结果",
            output_preview=f"artifact-{index}",
            correlation_id=f"step-{index}",
        )
        session.record_verification(
            f"{step} 验证通过",
            success=True,
            evidence=f"sha256:test-{index}",
            completed_step=step,
        )
        if index % 5 == 0:
            session.record_checkpoint(
                f"已经完成并验证前 {index} 个步骤。",
                title=f"长任务检查点 {index}",
            )
            # Exercise the exact JSON boundary used by on-disk persistence.
            encoded = json.dumps(build_workflow_snapshot(session).to_dict(), ensure_ascii=False)
            session = restore_workflow_session(json.loads(encoded))

    assert session.work.completed_steps == steps[:30]
    assert session.work.pending_steps == steps[30:]
    assert session.work.known_facts["budget_limit"] == "20 元，超过就停止"
    assert len(session.events.get_by_type(ContextEventType.VERIFICATION_RECORDED)) == 30
    assert len(session.events.get_by_type(ContextEventType.CHECKPOINT_RECORDED)) == 6

    # Retrying a tool result after a crash must not duplicate a completed step.
    session.record_tool_result(
        "local_worker",
        summary="步骤 30 重放结果",
        output_preview="artifact-30",
        correlation_id="step-30",
    )
    assert session.work.completed_steps.count("步骤 30") == 1
    assert session.work.pending_steps == steps[30:]


def test_second_round_blocker_and_spoken_answer_survive_restart() -> None:
    """A discovered paid boundary resumes from the same question after restart."""
    session = WorkflowSession()
    session.add_user_goal("复现基线并输出实验报告")
    session.add_reference(
        source=ContextSource.DOCUMENT,
        title="实验要求",
        content="完整阅读后发现必须租用 AutoDL GPU。",
    )
    question = ClarificationQuestion(
        id="deep-cost-autodl",
        question="继续实验需要付费算力，请确认平台和预算上限。",
        reason="材料精读后发现执行会产生费用。",
    )
    assert session.raise_question(question) is True
    session.work.transition(TaskStatus.WAITING_FOR_USER)

    restored = restore_workflow_session(
        json.loads(json.dumps(build_workflow_snapshot(session).to_dict()))
    )
    pending = [
        event
        for event in restored.events.get_by_type(ContextEventType.ASSISTANT_ASKED)
        if event.correlation_id == "deep-cost-autodl"
    ]
    assert len(pending) == 1
    assert pending[0].summary == question.question

    restored.answer_question(
        "deep-cost-autodl",
        "可以使用 AutoDL，预算上限 20 元，超过就停止。",
    )
    restored.work.transition(TaskStatus.READY_TO_ACT)
    final = restore_workflow_session(
        json.loads(json.dumps(build_workflow_snapshot(restored).to_dict()))
    )

    answers = final.events.get_by_type(ContextEventType.USER_ANSWERED)
    assert answers[-1].correlation_id == "deep-cost-autodl"
    assert "20 元" in answers[-1].summary
    assert final.work.interrupts_used == 1
    assert final.work.status is TaskStatus.READY_TO_ACT
