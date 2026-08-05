"""Tests for the single-turn collaboration coordinator."""

from datetime import datetime, timedelta, timezone

from cybercolleague.context import (
    ContextEventActor,
    ContextEventType,
    ContextImportance,
    ContextRole,
    ContextSource,
    IntakeDepth,
)
from cybercolleague.workflow import WorkflowSession, coordinate_collaboration


def test_coordinator_drives_a_complete_verified_loop():
    session = WorkflowSession()
    session.add_user_goal("Complete the research baseline experiment")

    directive = coordinate_collaboration(session)
    assert directive["action"] == "observe_context"
    assert directive["next_tool"] == "capture_screen"

    material = session.add_reference(
        content="Baseline code and accuracy requirements.",
        source=ContextSource.DOCUMENT,
        title="Research plan",
        role=ContextRole.CURRENT_STATE,
        importance=ContextImportance.HIGH,
        pinned=True,
    )
    directive = coordinate_collaboration(session)
    assert directive["action"] == "study_material"

    material.depth = IntakeDepth.STUDIED
    directive = coordinate_collaboration(
        session,
        deep_questions=["Which accuracy metric decides success?"],
    )
    assert directive["action"] == "ask_user"
    assert directive["question_id"].startswith("deep_material_question:")

    directive = coordinate_collaboration(
        session,
        deep_questions=["Which accuracy metric decides success?"],
        user_message="Top-1 accuracy must exceed 90%.",
    )
    assert directive["answered_question_id"].startswith("deep_material_question:")
    assert directive["action"] == "plan_task"

    session.work.replace_pending_steps(["Run baseline"])
    session.work.transition(session.work.status.READY_TO_ACT)
    session.events.record(
        ContextEventType.PLAN_BUILT,
        "Plan baseline run.",
        actor=ContextEventActor.ASSISTANT,
        payload={"steps": ["Run baseline"]},
    )
    directive = coordinate_collaboration(session, action_dimension="external_message")
    assert directive["action"] == "execute_step"
    assert directive["target"] == "Run baseline"
    assert directive["requires_confirmation"] is True

    session.record_tool_request(
        "experiment_runner",
        summary="Run baseline",
        correlation_id="baseline-1",
    )
    assert coordinate_collaboration(session)["action"] == "continue_execution"

    session.record_tool_result(
        "experiment_runner",
        summary="Baseline finished",
        success=True,
        correlation_id="baseline-1",
    )
    assert coordinate_collaboration(session)["action"] == "verify_result"

    session.record_verification(
        "Checked result file and metric",
        success=True,
        evidence="accuracy=0.91",
    )
    assert coordinate_collaboration(session)["action"] == "deliver_result"

    session.record_delivery("Delivered verified baseline", result_preview="results.json")
    assert coordinate_collaboration(session)["action"] == "complete"

    session.record_review("User approved the verified result.", decision="approved")
    approved = coordinate_collaboration(session)
    assert approved["action"] == "complete"
    assert approved["task_status"] == "DONE"


def test_coordinator_waits_for_a_surfaced_question_without_repeating_it():
    session = WorkflowSession()
    session.add_user_goal("Implement the concrete parser feature")
    material = session.add_reference(
        content="Parser source",
        source=ContextSource.CODE,
        role=ContextRole.CURRENT_STATE,
    )
    material.depth = IntakeDepth.STUDIED

    first = coordinate_collaboration(session, checklist_questions=["Which input format?"])
    waiting = coordinate_collaboration(session, checklist_questions=["Which input format?"])
    answered = coordinate_collaboration(
        session,
        checklist_questions=["Which input format?"],
        user_message="JSON Lines.",
    )

    assert first["action"] == "ask_user"
    assert waiting["action"] == "wait_for_user"
    assert waiting["question_id"] == first["question_id"]
    assert answered["answered_question_id"] == first["question_id"]
    assert answered["action"] == "plan_task"


def test_current_screen_reference_refreshes_observation_without_consuming_pending_answer():
    session = WorkflowSession()
    session.add_user_goal("Implement the concrete parser feature")
    material = session.add_reference(
        content="Parser source",
        source=ContextSource.CODE,
        role=ContextRole.CURRENT_STATE,
    )
    material.depth = IntakeDepth.STUDIED
    first = coordinate_collaboration(session, checklist_questions=["Which input format?"])

    directive = coordinate_collaboration(
        session,
        checklist_questions=["Which input format?"],
        user_message="先看一下这个窗口，我刚打开了新的结果。",
    )

    assert first["action"] == "ask_user"
    assert directive["action"] == "observe_context"
    assert directive["answered_question_id"] == ""


def test_active_turn_refreshes_a_stale_desktop_observation():
    session = WorkflowSession()
    session.add_user_goal("Continue the concrete analysis task")
    screen = session.add_reference(
        content="Earlier desktop",
        source=ContextSource.SCREEN,
        role=ContextRole.CURRENT_STATE,
    )
    screen.depth = IntakeDepth.STUDIED
    screen.created_at = datetime.now(timezone.utc) - timedelta(minutes=6)

    directive = coordinate_collaboration(session, user_message="继续完成分析。")

    assert directive["action"] == "observe_context"
    assert directive["next_tool"] == "capture_screen"
