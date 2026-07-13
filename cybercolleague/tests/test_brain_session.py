"""Tests for the shared three-phase brain session."""

from cybercolleague.context import ContextImportance, ContextRole, ContextSource
from cybercolleague.workflow import BrainMemoryLayer, BrainPhase, BrainSession, WorkflowEngine
from cybercolleague.workflow.loop import build_loop_progress
from cybercolleague.workflow.service import WorkflowService


def test_brain_phase_checkpoint_is_not_reported_as_task_execution():
    brain = BrainSession()
    brain.add_user_goal("Inspect the current project")
    brain.set_phase(BrainPhase.QUICK_INTAKE)

    progress = build_loop_progress(brain.work, brain.context.items, brain.events.events)
    execution = next(stage for stage in progress["stages"] if stage["name"] == "execution")

    assert execution["state"] == "missing"
    assert execution["evidence_count"] == 0


def test_brain_session_stores_phase_memory_in_one_shared_context():
    """Test all phases write to one durable task brain."""
    brain = BrainSession()
    brain.add_user_goal("Improve Cherry Studio task collaboration")

    quick = brain.remember(
        "User wants fast video/screen intake before deep work.",
        layer=BrainMemoryLayer.WORKING,
        phase=BrainPhase.QUICK_INTAKE,
        title="Initial task shape",
        importance=ContextImportance.HIGH,
    )
    brain.set_phase(BrainPhase.DEEP_RESEARCH)
    research = brain.remember(
        "Cherry should execute, CyberColleague should understand and guard context.",
        layer=BrainMemoryLayer.RESEARCH,
        title="Architecture finding",
        role=ContextRole.DECISION,
        source=ContextSource.DOCUMENT,
        importance=ContextImportance.HIGH,
    )
    brain.set_phase(BrainPhase.EXECUTION)
    execution = brain.remember(
        "Wire the shared brain handoff into Cherry/Hermes instead of emitting a final prompt.",
        layer=BrainMemoryLayer.EXECUTION,
        title="Execution direction",
        role=ContextRole.CURRENT_STATE,
        importance=ContextImportance.CRITICAL,
    )

    assert quick in brain.context.items
    assert research in brain.context.items
    assert execution in brain.context.items
    assert brain.recall_memory(layer=BrainMemoryLayer.WORKING) == [quick]
    assert brain.recall_memory(phase=BrainPhase.DEEP_RESEARCH) == [research]
    assert brain.recall_memory(layer=BrainMemoryLayer.EXECUTION) == [execution]
    assert brain.current_phase() == BrainPhase.EXECUTION


def test_brain_handoff_exposes_shared_memory_to_execution_agents():
    """Test the execution handoff contains memory from every phase."""
    brain = BrainSession()
    brain.add_user_goal("Build a persistent AI colleague")
    brain.remember(
        "Phase one captures first-layer task facts.",
        layer=BrainMemoryLayer.WORKING,
        phase=BrainPhase.QUICK_INTAKE,
    )
    brain.remember(
        "Phase two researches risks and deeper questions.",
        layer=BrainMemoryLayer.RESEARCH,
        phase=BrainPhase.DEEP_RESEARCH,
    )
    brain.remember(
        "Hermes keeps long-term project decisions available.",
        layer=BrainMemoryLayer.LONG_TERM,
        phase=BrainPhase.DEEP_RESEARCH,
        metadata={"memory_provider": "hermes"},
    )
    brain.set_phase(BrainPhase.EXECUTION)

    handoff = brain.build_brain_handoff()

    assert handoff["session_id"] == brain.work.id
    assert handoff["current_phase"] == "execution"
    assert handoff["task_status"] == "NEW"
    assert handoff["pending_steps"] == []
    assert handoff["completed_steps"] == []
    assert handoff["interrupts_remaining"] == brain.work.interrupt_budget
    assert handoff["memory_by_layer"]["working"][0]["content"] == (
        "Phase one captures first-layer task facts."
    )
    assert handoff["memory_by_layer"]["research"][0]["content"] == (
        "Phase two researches risks and deeper questions."
    )
    assert handoff["memory_by_layer"]["long_term"][0]["content"] == (
        "Hermes keeps long-term project decisions available."
    )
    assert "Goal: Build a persistent AI colleague" in handoff["agent_context"]


def test_brain_session_still_works_with_workflow_engine():
    """Test BrainSession remains compatible with existing workflow orchestration."""
    brain = BrainSession()
    brain.add_user_goal("Connect CyberColleague to Cherry Studio")
    brain.answer_question("missing_project_scope", "stage3 app and workflow module")
    brain.answer_question("missing_expected_output", "code and architecture docs")
    brain.answer_question("missing_execution_boundary", "ask before external effects")

    turn = WorkflowEngine(brain).advance()

    assert turn.kind.value == "ready_to_act"
    assert turn.session_id == brain.work.id


def test_workflow_service_persists_and_reloads_brain_memory(tmp_path):
    """Test service-level brain methods survive persistence round trips."""
    service = WorkflowService(base_dir=tmp_path)
    started = service.start_brain("Make CyberColleague usable through Cherry Studio")

    service.set_brain_phase(started.session.work.id, BrainPhase.DEEP_RESEARCH)
    service.remember_brain_memory(
        started.session.work.id,
        "Execution must consume shared memory instead of a final prompt.",
        layer=BrainMemoryLayer.RESEARCH,
        title="Brain contract",
        importance=ContextImportance.HIGH,
    )

    handoff = service.get_brain_handoff(started.session.work.id)

    assert handoff["current_phase"] == "deep_research"
    assert handoff["memory_by_layer"]["research"][0]["title"] == "Brain contract"
    assert handoff["memory_by_layer"]["research"][0]["content"] == (
        "Execution must consume shared memory instead of a final prompt."
    )
