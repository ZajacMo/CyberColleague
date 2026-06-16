"""Tests for workflow CLI helpers."""

import argparse
import json

import pytest

from cybercolleague.workflow.cli import add_workflow_parser, handle_workflow_command
from cybercolleague.workflow.service import WorkflowService


def test_context_update_command_updates_item(tmp_path, capsys):
    """Test the CLI can reclassify and annotate context items."""
    service = WorkflowService(base_dir=tmp_path)
    started = service.start_workflow("Continue research")
    opened = service.open_resource(
        started.session.work.id,
        title="paper.pdf",
        uri_or_path="/work/paper.pdf",
        description="User opened this paper.",
    )
    item_id = opened.session.context.items[-1].id

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    add_workflow_parser(subparsers)
    args = parser.parse_args(
        [
            "workflow",
            "context-update",
            "--base-dir",
            str(tmp_path),
            "--id",
            started.session.work.id,
            "--item",
            item_id,
            "--role",
            "current_state",
            "--importance",
            "high",
            "--pinned",
            "--note",
            "Methods section is the key evidence.",
            "--json",
        ]
    )

    handle_workflow_command(args)

    output = json.loads(capsys.readouterr().out)
    item = output["snapshot"]["context"]["items"][-1]
    assert item["role"] == "current_state"
    assert item["importance"] == "high"
    assert item["pinned"] is True
    assert "Methods section is the key evidence." in item["content"]


def test_context_update_command_requires_a_change(tmp_path):
    """Test the CLI rejects empty context updates."""
    service = WorkflowService(base_dir=tmp_path)
    started = service.start_workflow("Continue research")
    opened = service.open_resource(
        started.session.work.id,
        title="paper.pdf",
        uri_or_path="/work/paper.pdf",
        description="User opened this paper.",
    )
    item_id = opened.session.context.items[-1].id

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    add_workflow_parser(subparsers)
    args = parser.parse_args(
        [
            "workflow",
            "context-update",
            "--base-dir",
            str(tmp_path),
            "--id",
            started.session.work.id,
            "--item",
            item_id,
        ]
    )

    with pytest.raises(ValueError, match="At least one context update"):
        handle_workflow_command(args)


def test_resume_command_uses_latest_workflow(tmp_path, capsys):
    """Test the CLI resume command prints the latest workflow handoff."""
    service = WorkflowService(base_dir=tmp_path)
    older = service.start_workflow("Older workflow")
    service.start_workflow("Newer workflow")
    service.record_checkpoint(older.session.work.id, "Older checkpoint")

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    add_workflow_parser(subparsers)
    args = parser.parse_args(
        [
            "workflow",
            "resume",
            "--base-dir",
            str(tmp_path),
        ]
    )

    handle_workflow_command(args)

    output = json.loads(capsys.readouterr().out)
    assert output["session_id"] == older.session.work.id
    assert output["goal"] == "Older workflow"
    assert "Older checkpoint" in output["handoff_prompt"]


def test_brain_commands_write_memory_and_show_handoff(tmp_path, capsys):
    """Test CLI brain commands create and expose shared memory."""
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    add_workflow_parser(subparsers)

    start_args = parser.parse_args(
        [
            "workflow",
            "brain-start",
            "--base-dir",
            str(tmp_path),
            "--goal",
            "Build a usable shared brain",
        ]
    )
    handle_workflow_command(start_args)
    started = json.loads(capsys.readouterr().out)
    session_id = started["session_id"]

    memory_args = parser.parse_args(
        [
            "workflow",
            "brain-memory",
            "--base-dir",
            str(tmp_path),
            "--id",
            session_id,
            "--text",
            "Cherry should execute with shared task memory.",
            "--layer",
            "execution",
            "--phase",
            "execution",
            "--title",
            "Execution contract",
        ]
    )
    handle_workflow_command(memory_args)
    capsys.readouterr()

    handoff_args = parser.parse_args(
        [
            "workflow",
            "brain-handoff",
            "--base-dir",
            str(tmp_path),
            "--id",
            session_id,
        ]
    )
    handle_workflow_command(handoff_args)

    handoff = json.loads(capsys.readouterr().out)
    assert handoff["session_id"] == session_id
    assert handoff["memory_by_layer"]["execution"][0]["title"] == "Execution contract"
