"""Session-level clarification policy using task state, context, and events."""

from __future__ import annotations

from cybercolleague.context import ContextEventType, ContextRole, ContextSource

from .clarification import (
    AnswerType,
    ClarificationQuestion,
    InterruptCost,
    generate_clarifying_questions,
)
from .guidance import build_resource_role_question
from .session import WorkflowSession


_WORK_MATERIAL_SOURCES = {
    ContextSource.CODE,
    ContextSource.DOCUMENT,
    ContextSource.PDF,
    ContextSource.DATASET,
    ContextSource.SPREADSHEET,
    ContextSource.PRESENTATION,
    ContextSource.OBSIDIAN,
    ContextSource.FILE,
}


def generate_session_questions(
    session: WorkflowSession,
    *,
    record_events: bool = False,
) -> list[ClarificationQuestion]:
    """Generate useful, non-duplicative questions for a full workflow session."""
    candidates = _candidate_questions(session)
    asked_ids = _asked_question_ids(session)
    answered_ids = _answered_question_ids(session)
    questions = [
        question for question in candidates
        if question.id not in asked_ids and question.id not in answered_ids
    ]

    if record_events:
        for question in questions:
            record_session_question_asked(session, question.id)
    return questions


def get_active_session_questions(
    session: WorkflowSession,
    *,
    record_events: bool = False,
) -> list[ClarificationQuestion]:
    """Return pending questions plus newly generated questions."""
    pending = get_pending_session_questions(session)
    new_questions = generate_session_questions(session, record_events=record_events)
    seen = {question.id for question in pending}
    combined = list(pending)
    for question in new_questions:
        if question.id not in seen:
            combined.append(question)
            seen.add(question.id)
    return combined


def get_required_session_questions(session: WorkflowSession) -> list[ClarificationQuestion]:
    """Return required questions that have not already been answered."""
    answered_ids = _answered_question_ids(session)
    return [
        question
        for question in _candidate_questions(session)
        if question.required and question.id not in answered_ids
    ]


def get_pending_session_questions(session: WorkflowSession) -> list[ClarificationQuestion]:
    """Return asked-but-unanswered questions that are still relevant."""
    candidates = {question.id: question for question in _candidate_questions(session)}
    answered_ids = _answered_question_ids(session)
    pending = []
    for event in session.events.get_by_type(ContextEventType.ASSISTANT_ASKED):
        question_id = event.correlation_id
        if question_id in candidates and question_id not in answered_ids:
            pending.append(candidates[question_id])
    return _dedupe_questions(pending)


def record_session_question_asked(
    session: WorkflowSession,
    question_id: str,
) -> ClarificationQuestion | None:
    """Record that a candidate question was actually surfaced to the user."""
    candidates = {question.id: question for question in _candidate_questions(session)}
    question = candidates.get(question_id)
    if question is None:
        return None
    if question_id in _answered_question_ids(session):
        return question
    if question_id not in _asked_question_ids(session):
        session.events.record_assistant_asked(
            question.question,
            correlation_id=question.id,
        )
    return question


def _candidate_questions(session: WorkflowSession) -> list[ClarificationQuestion]:
    questions = list(generate_clarifying_questions(session.work))

    if not session.work.goal.strip():
        return questions

    if _has_work_material_reference(session):
        questions = [
            question for question in questions
            if question.id != "missing_project_scope"
        ]

    if not _has_pinned_non_goal_context(session):
        questions.append(
            ClarificationQuestion(
                id="missing_core_context",
                question="有没有最重要的资料、笔记或背景需要我优先记住？",
                reason="A desktop collaborator needs the user's priority context, not only the goal.",
                required=False,
                answer_type=AnswerType.FREE_TEXT,
                interrupt_cost=InterruptCost.MEDIUM,
            )
        )

    if _has_reference_without_explanation(session):
        reference = _latest_generic_reference(session)
        questions.append(
            ClarificationQuestion(
                id="reference_role_unclear",
                question=_reference_role_question(reference),
                reason="References are more useful when their role in the task is explicit.",
                required=False,
                answer_type=AnswerType.FREE_TEXT,
                interrupt_cost=InterruptCost.MEDIUM,
            )
        )

    if "expected_output" not in session.work.known_facts:
        questions.append(
            ClarificationQuestion(
                id="missing_expected_output",
                question="你希望我最终交付什么形式的结果？比如代码、实验分析、文档、计划，还是操作完成。",
                reason="The workflow needs a deliverable target before deciding when the task is done.",
                required=False,
                answer_type=AnswerType.CHOICE,
                interrupt_cost=InterruptCost.LOW,
            )
        )

    if "execution_boundary" not in session.work.known_facts:
        questions.append(
            ClarificationQuestion(
                id="missing_execution_boundary",
                question="哪些操作需要我先问你？比如租 GPU、付费、推送代码——其他默认我直接做。",
                reason="Spend, deploy, and external-message actions need explicit user permission; routine edits run autonomously.",
                required=False,
                answer_type=AnswerType.FREE_TEXT,
                interrupt_cost=InterruptCost.HIGH,
            )
        )

    return questions


def _asked_question_ids(session: WorkflowSession) -> set[str]:
    return {
        event.correlation_id
        for event in session.events.get_by_type(ContextEventType.ASSISTANT_ASKED)
        if event.correlation_id
    }


def _answered_question_ids(session: WorkflowSession) -> set[str]:
    return {
        event.correlation_id
        for event in session.events.get_by_type(ContextEventType.USER_ANSWERED)
        if event.correlation_id
    }


def _dedupe_questions(questions: list[ClarificationQuestion]) -> list[ClarificationQuestion]:
    seen = set()
    deduped = []
    for question in questions:
        if question.id not in seen:
            deduped.append(question)
            seen.add(question.id)
    return deduped


def _has_work_material_reference(session: WorkflowSession) -> bool:
    """Return True if the user already shared a concrete work artifact."""
    return any(
        item.source in _WORK_MATERIAL_SOURCES
        for item in session.context.items
    )


def _has_pinned_non_goal_context(session: WorkflowSession) -> bool:
    return any(
        item.pinned and item.role != ContextRole.GOAL
        for item in session.context.items
    )


def _has_reference_without_explanation(session: WorkflowSession) -> bool:
    references = session.context.get_by_role(ContextRole.REFERENCE)
    if not references:
        return False
    explanatory_roles = {
        ContextRole.IMPORTANT_NOTE,
        ContextRole.CURRENT_STATE,
        ContextRole.PROBLEM,
        ContextRole.DECISION,
    }
    return not any(item.role in explanatory_roles for item in session.context.items)


def _latest_generic_reference(session: WorkflowSession):
    references = session.context.get_by_role(ContextRole.REFERENCE)
    if not references:
        return None
    return references[-1]


def _reference_role_question(reference) -> str:
    return build_resource_role_question(reference)
