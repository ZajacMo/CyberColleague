"""Tests for the dimensional execution boundary."""

import pytest

from cybercolleague.workflow import WorkflowSession
from cybercolleague.workflow.execution_boundary import (
    DEFAULT_BOUNDARY,
    normalize_boundary,
    requires_confirmation,
)


class TestNormalizeBoundary:
    """Test boundary value normalization."""

    def test_none_uses_default_map(self):
        assert normalize_boundary(None) == DEFAULT_BOUNDARY

    def test_dict_merges_into_defaults(self):
        merged = normalize_boundary({"file_change": "ask"})

        assert merged["file_change"] == "ask"
        assert merged["spend_money"] == "ask"
        assert merged["run_command"] == "auto"

    def test_dict_ignores_unknown_dimensions_and_modes(self):
        merged = normalize_boundary({"file_change": "yolo", "ghost": "auto"})

        assert merged == DEFAULT_BOUNDARY

    def test_legacy_string_with_ask_keyword_pauses_routine_actions(self):
        merged = normalize_boundary("先问我再改代码")

        assert merged["file_change"] == "ask"
        assert merged["run_command"] == "ask"

    def test_legacy_string_without_ask_keyword_runs_routine_actions_freely(self):
        merged = normalize_boundary("放手做")

        assert merged["file_change"] == "auto"
        assert merged["run_command"] == "auto"
        assert merged["spend_money"] == "ask"


class TestRequiresConfirmation:
    """Test dimensional confirmation lookups."""

    def test_default_lets_file_change_run_autonomously(self):
        assert requires_confirmation(None, dimension="file_change") is False

    def test_default_pauses_spend_money(self):
        assert requires_confirmation(None, dimension="spend_money") is True

    def test_dict_value_overrides_default(self):
        boundary = {"file_change": "ask"}

        assert requires_confirmation(boundary, dimension="file_change") is True
        assert requires_confirmation(boundary, dimension="spend_money") is True

    def test_unknown_dimension_falls_back_to_default_dimension(self):
        boundary = {"file_change": "ask"}

        assert requires_confirmation(boundary, dimension="not_a_dimension") is True

    def test_legacy_string_pauses_routine_actions_when_user_asked(self):
        assert requires_confirmation("ask before edits", dimension="file_change") is True


class TestWorkflowSessionExecutionBoundary:
    """Test session helpers for boundary updates."""

    def test_get_execution_boundary_defaults_when_unset(self):
        session = WorkflowSession()

        assert session.get_execution_boundary() == DEFAULT_BOUNDARY

    def test_set_execution_boundary_updates_single_dimension(self):
        session = WorkflowSession()

        boundary = session.set_execution_boundary("file_change", "ask")

        assert boundary["file_change"] == "ask"
        assert boundary["spend_money"] == "ask"
        assert session.work.known_facts["execution_boundary"]["file_change"] == "ask"

    def test_set_execution_boundary_rejects_unknown_dimension(self):
        session = WorkflowSession()

        with pytest.raises(ValueError):
            session.set_execution_boundary("ghost", "ask")

    def test_set_execution_boundary_rejects_unknown_mode(self):
        session = WorkflowSession()

        with pytest.raises(ValueError):
            session.set_execution_boundary("file_change", "yolo")

    def test_legacy_string_answer_still_loads_as_normalized_boundary(self):
        session = WorkflowSession()
        session.work.add_fact("execution_boundary", "ask before edits")

        boundary = session.get_execution_boundary()

        assert boundary["file_change"] == "ask"
        assert boundary["spend_money"] == "ask"
