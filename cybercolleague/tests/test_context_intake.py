"""Tests for workspace context intake primitives."""

from cybercolleague.context.intake import (
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    WorkspaceContext,
    infer_context_role,
    infer_context_source,
)


class TestContextItem:
    """Test individual context item behavior."""

    def test_pin_marks_item_high_priority(self):
        """Test pinned items are treated as high priority."""
        item = ContextItem(
            source=ContextSource.PDF,
            role=ContextRole.REFERENCE,
            title="paper.pdf",
            content="Methods section is important.",
        )

        item.pin()

        assert item.pinned is True
        assert item.is_high_priority() is True

    def test_high_importance_is_high_priority(self):
        """Test high importance matters even without pinning."""
        item = ContextItem(
            source=ContextSource.OBSIDIAN,
            role=ContextRole.CURRENT_STATE,
            content="Project roadmap note.",
            importance=ContextImportance.HIGH,
        )

        assert item.is_high_priority() is True

    def test_prompt_line_includes_source_role_and_path(self):
        """Test compact prompt formatting includes useful identifiers."""
        item = ContextItem(
            source=ContextSource.CODE,
            role=ContextRole.PROBLEM,
            title="training.py",
            uri_or_path="src/training.py",
            content="User says this file contains the failing training loop.",
        )

        line = item.to_prompt_line()

        assert "code/problem" in line
        assert "training.py" in line
        assert "src/training.py" in line


class TestWorkspaceContext:
    """Test workspace context collection behavior."""

    def test_add_user_note_defaults_to_pinned_important_note(self):
        """Test user explanations are pinned by default."""
        context = WorkspaceContext(session_id="abc123")

        item = context.add_user_note(
            "这个 Obsidian 页面是科研项目总纲。",
            title="Project Plan",
        )

        assert item.source == ContextSource.USER_SPEECH
        assert item.role == ContextRole.IMPORTANT_NOTE
        assert item.pinned is True
        assert context.get_pinned_items() == [item]

    def test_filter_by_source_and_role(self):
        """Test retrieving context by source and role."""
        context = WorkspaceContext(session_id="abc123")
        pdf_item = context.add_item(
            ContextItem(
                source=ContextSource.PDF,
                role=ContextRole.REFERENCE,
                title="paper.pdf",
                content="The user highlighted the experiment setup.",
            )
        )
        problem_item = context.add_item(
            ContextItem(
                source=ContextSource.CODE,
                role=ContextRole.PROBLEM,
                title="model.py",
                content="The current model training is unstable.",
            )
        )

        assert context.get_by_source(ContextSource.PDF) == [pdf_item]
        assert context.get_by_role(ContextRole.PROBLEM) == [problem_item]

    def test_pin_item_returns_true_when_found(self):
        """Test pinning an item by id."""
        context = WorkspaceContext(session_id="abc123")
        item = context.add_item(
            ContextItem(
                source=ContextSource.DATASET,
                role=ContextRole.REFERENCE,
                content="The third column is the most important feature.",
            )
        )

        pinned = context.pin_item(item.id)

        assert pinned is True
        assert item.pinned is True

    def test_set_item_pinned_toggles_pin_state(self):
        """Test toggling an item's pinned state by id."""
        context = WorkspaceContext(session_id="abc123")
        item = context.add_user_note("Important note", pinned=True)

        unpinned = context.set_item_pinned(item.id, False)
        pinned = context.set_item_pinned(item.id, True)
        missing = context.set_item_pinned("missing", True)

        assert unpinned is True
        assert pinned is True
        assert missing is False
        assert item.pinned is True

    def test_set_item_role_updates_usage(self):
        """Test context item role can be updated after user explanation."""
        context = WorkspaceContext(session_id="abc123")
        item = context.add_item(
            ContextItem(
                source=ContextSource.DOCUMENT,
                role=ContextRole.REFERENCE,
                content="A report the user opened.",
            )
        )

        updated = context.set_item_role(item.id, ContextRole.CURRENT_STATE)
        missing = context.set_item_role("missing", ContextRole.PROBLEM)

        assert updated is True
        assert missing is False
        assert item.role == ContextRole.CURRENT_STATE

    def test_update_item_changes_usage_fields(self):
        """Test common context usage fields can be updated together."""
        context = WorkspaceContext(session_id="abc123")
        item = context.add_item(
            ContextItem(
                source=ContextSource.PDF,
                role=ContextRole.REFERENCE,
                content="A paper the user opened.",
            )
        )

        updated = context.update_item(
            item.id,
            role=ContextRole.CURRENT_STATE,
            importance=ContextImportance.HIGH,
            pinned=True,
            note="Methods section is the key evidence.",
        )
        missing = context.update_item("missing", pinned=True)

        assert updated == item
        assert missing is None
        assert item.role == ContextRole.CURRENT_STATE
        assert item.importance == ContextImportance.HIGH
        assert item.pinned is True
        assert "Methods section is the key evidence." in item.content

    def test_prompt_context_prioritizes_pinned_items(self):
        """Test prompt context puts pinned guidance first."""
        context = WorkspaceContext(session_id="abc123")
        context.add_item(
            ContextItem(
                source=ContextSource.WEBPAGE,
                role=ContextRole.BACKGROUND,
                content="A search result about related work.",
                importance=ContextImportance.LOW,
            )
        )
        context.add_user_note(
            "这个 PDF 的方法部分最重要。",
            title="Important paper",
        )

        prompt = context.build_prompt_context()

        assert "Pinned context:" in prompt
        assert "Additional context:" in prompt
        assert prompt.index("这个 PDF 的方法部分最重要。") < prompt.index("A search result")

    def test_empty_prompt_context(self):
        """Test empty context has a stable prompt representation."""
        context = WorkspaceContext(session_id="abc123")

        assert context.build_prompt_context() == "Workspace context: none"


class TestContextSourceInference:
    """Test broad resource source inference."""

    def test_infers_common_office_and_media_sources(self):
        """Test common work files map to useful source types."""
        cases = {
            "paper.pdf": ContextSource.PDF,
            "proposal.docx": ContextSource.DOCUMENT,
            "diagram.png": ContextSource.IMAGE,
            "analysis.xlsx": ContextSource.SPREADSHEET,
            "slides.pptx": ContextSource.PRESENTATION,
            "https://example.com/project": ContextSource.WEBPAGE,
            "src/app.py": ContextSource.CODE,
            "data/results.csv": ContextSource.DATASET,
        }

        for value, expected in cases.items():
            assert infer_context_source(uri_or_path=value) == expected

    def test_mime_type_takes_priority(self):
        """Test MIME type can identify resources before file extension."""
        assert (
            infer_context_source(
                uri_or_path="download",
                mime_type="image/png",
            )
            == ContextSource.IMAGE
        )
        assert (
            infer_context_source(
                title="report",
                mime_type="application/pdf",
            )
            == ContextSource.PDF
        )

    def test_infers_cloud_document_links(self):
        """Test common cloud office links are treated as work materials."""
        cases = {
            "https://docs.google.com/document/d/abc/edit": ContextSource.DOCUMENT,
            "https://docs.google.com/spreadsheets/d/abc/edit": ContextSource.SPREADSHEET,
            "https://docs.google.com/presentation/d/abc/edit": ContextSource.PRESENTATION,
            "https://example.com/files/paper.pdf": ContextSource.PDF,
            "https://team.sharepoint.com/:w:/r/sites/project/report": ContextSource.DOCUMENT,
            "https://team.sharepoint.com/:x:/r/sites/project/sheet": ContextSource.SPREADSHEET,
            "https://team.sharepoint.com/:p:/r/sites/project/deck": ContextSource.PRESENTATION,
        }

        for value, expected in cases.items():
            assert infer_context_source(uri_or_path=value) == expected


class TestContextRoleInference:
    """Test broad resource role inference."""

    def test_infers_common_resource_roles(self):
        """Test short explanations map to workflow usage roles."""
        cases = {
            "This is the current progress report.": ContextRole.CURRENT_STATE,
            "This file shows the main error.": ContextRole.PROBLEM,
            "This document is background material.": ContextRole.BACKGROUND,
            "This contains the final deliverable target.": ContextRole.GOAL,
            "This records a confirmed decision.": ContextRole.DECISION,
        }

        for text, expected in cases.items():
            assert infer_context_role(text) == expected
