"""Tests for the interrupt budget guard."""

from cybercolleague.workflow import WorkflowService, WorkflowSession
from cybercolleague.workflow.clarification import (
    ClarificationQuestion,
    InterruptCost,
)
from cybercolleague.workflow.guidance import build_workflow_guidance
from cybercolleague.workflow.state import DEFAULT_INTERRUPT_BUDGET, WorkSession


class TestWorkSessionInterruptBudget:
    """Test interrupt budget bookkeeping on the work session."""

    def test_default_budget_uses_module_constant(self):
        session = WorkSession()

        assert session.interrupt_budget == DEFAULT_INTERRUPT_BUDGET
        assert session.interrupts_remaining() == DEFAULT_INTERRUPT_BUDGET

    def test_record_interrupt_decrements_remaining(self):
        session = WorkSession(interrupt_budget=2)

        assert session.record_interrupt() == 1
        assert session.record_interrupt() == 0
        assert session.record_interrupt() == 0
        assert session.interrupts_used == 3

    def test_set_interrupt_budget_overrides_default(self):
        session = WorkSession()
        session.set_interrupt_budget(1)

        assert session.interrupt_budget == 1
        assert session.interrupts_remaining() == 1

    def test_to_dict_round_trip_preserves_budget(self):
        session = WorkSession(interrupt_budget=4)
        session.record_interrupt()

        restored = WorkSession.from_dict(session.to_dict())

        assert restored.interrupt_budget == 4
        assert restored.interrupts_used == 1

    def test_from_dict_defaults_when_field_missing(self):
        snapshot = WorkSession().to_dict()
        snapshot.pop("interrupt_budget")
        snapshot.pop("interrupts_used")

        restored = WorkSession.from_dict(snapshot)

        assert restored.interrupt_budget == DEFAULT_INTERRUPT_BUDGET
        assert restored.interrupts_used == 0


class TestWorkflowSessionInterruptIntegration:
    """Test interrupt counting through the workflow session helpers."""

    def test_answer_question_records_an_interrupt(self):
        session = WorkflowSession()
        session.add_user_goal("Continue research")

        before = session.work.interrupts_used
        session.answer_question("missing_expected_output", "code and notes")

        assert session.work.interrupts_used == before + 1


class TestGuidanceBudgetGate:
    """Test guidance routing under interrupt budget pressure."""

    def _question(self, question_id: str, cost: InterruptCost) -> dict:
        question = ClarificationQuestion(
            id=question_id,
            question="?",
            reason="?",
            required=True,
            interrupt_cost=cost,
        )
        return {
            "id": question.id,
            "question": question.question,
            "reason": question.reason,
            "required": question.required,
            "answer_type": question.answer_type.value,
            "interrupt_cost": question.interrupt_cost.value,
        }

    def test_exhausted_budget_skips_low_cost_ask(self):
        low_cost = self._question("missing_expected_output", InterruptCost.LOW)

        guidance = build_workflow_guidance(
            status="READY_TO_ACT",
            next_step_title="Execute the next step",
            blocking_questions=[low_cost],
            clarification_summary={
                "has_blockers": True,
                "next_question": low_cost,
            },
            interrupts_remaining=0,
        )

        assert guidance["primary_intent"] != "ask_user"

    def test_exhausted_budget_still_asks_high_cost_question(self):
        high_cost = self._question("missing_execution_boundary", InterruptCost.HIGH)

        guidance = build_workflow_guidance(
            status="READY_TO_ACT",
            next_step_title="Execute the next step",
            blocking_questions=[high_cost],
            clarification_summary={
                "has_blockers": True,
                "next_question": high_cost,
            },
            interrupts_remaining=0,
        )

        assert guidance["primary_intent"] == "ask_user"

    def test_exhausted_budget_skips_resource_followup(self):
        guidance = build_workflow_guidance(
            status="READY_TO_ACT",
            next_step_title="Execute the next step",
            context_inventory={
                "resource_followups": [
                    {
                        "id": "r1",
                        "title": "paper.pdf",
                        "source": "pdf",
                        "question": "What matters in this paper?",
                    }
                ],
            },
            interrupts_remaining=0,
        )

        assert guidance["primary_intent"] != "ask_resource_detail"

    def test_full_budget_still_asks_resource_followup(self):
        guidance = build_workflow_guidance(
            status="READY_TO_ACT",
            next_step_title="Execute the next step",
            context_inventory={
                "resource_followups": [
                    {
                        "id": "r1",
                        "title": "paper.pdf",
                        "source": "pdf",
                        "question": "What matters in this paper?",
                    }
                ],
            },
            interrupts_remaining=3,
        )

        assert guidance["primary_intent"] == "ask_resource_detail"


class TestServiceSurfacesBudget:
    """Test the service layer exposes interrupt budget fields."""

    def test_next_action_includes_budget_fields(self, tmp_path):
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        next_action = service.get_next_action(started.session.work.id)

        assert next_action["interrupt_budget"] == DEFAULT_INTERRUPT_BUDGET
        assert next_action["interrupts_used"] == 0
        assert next_action["interrupts_remaining"] == DEFAULT_INTERRUPT_BUDGET

    def test_handoff_includes_budget_fields(self, tmp_path):
        service = WorkflowService(base_dir=tmp_path)
        started = service.start_workflow("Continue research")

        handoff = service.get_handoff(started.session.work.id)

        assert handoff["interrupt_budget"] == DEFAULT_INTERRUPT_BUDGET
        assert handoff["interrupts_used"] == 0
        assert handoff["interrupts_remaining"] == DEFAULT_INTERRUPT_BUDGET
