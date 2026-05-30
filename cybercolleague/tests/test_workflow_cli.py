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
