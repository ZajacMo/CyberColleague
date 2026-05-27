"""Tests for workspace context event logging."""

from cybercolleague.context import (
    ContextEvent,
    ContextEventActor,
    ContextEventLog,
    ContextEventStatus,
    ContextEventType,
    ContextImportance,
    ContextSource,
)


class TestContextEvent:
    """Test individual context event behavior."""

    def test_mark_applied(self):
        """Test marking an event as applied."""
        event = ContextEvent(
            event_type=ContextEventType.USER_SAID,
            summary="The user explained the project.",
        )

        event.mark_applied()

        assert event.status == ContextEventStatus.APPLIED

    def test_link_context_item_avoids_duplicates(self):
        """Test linking context items to events."""
        event = ContextEvent(
            event_type=ContextEventType.CONTEXT_ITEM_ADDED,
            summary="Added context.",
        )

        event.link_context_item("item123")
        event.link_context_item("item123")

        assert event.context_item_ids == ["item123"]

    def test_timeline_line_contains_actor_type_source_and_summary(self):
        """Test compact timeline formatting."""
        event = ContextEvent(
            event_type=ContextEventType.REFERENCE_ADDED,
            summary="Added paper reference.",
            actor=ContextEventActor.USER,
            source=ContextSource.PDF,
        )

        line = event.to_timeline_line()

        assert "user/reference_added/pdf" in line
        assert "Added paper reference." in line


class TestContextEventLog:
    """Test event log filtering and prompt formatting."""

    def test_record_creates_event(self):
        """Test generic structured event recording."""
        log = ContextEventLog(session_id="abc123")

        event = log.record(
            ContextEventType.USER_MARKED_IMPORTANT,
            "The dataset third column matters most.",
            source=ContextSource.DATASET,
            importance=ContextImportance.HIGH,
            context_item_ids=["ctx1"],
            tags=["dataset"],
        )

        assert event in log.events
        assert event.source == ContextSource.DATASET
        assert event.context_item_ids == ["ctx1"]
        assert event.tags == ["dataset"]

    def test_helpers_record_common_events(self):
        """Test helper methods for common collaboration events."""
        log = ContextEventLog(session_id="abc123")

        said = log.record_user_said("This note is the project outline.")
        opened = log.record_resource_opened(
            "Project Plan",
            source=ContextSource.OBSIDIAN,
            resource_uri="obsidian://project-plan",
        )
        asked = log.record_assistant_asked("Which module should I inspect?", correlation_id="q1")
        answered = log.record_user_answered("Start with workflow.", correlation_id="q1")

        assert said.event_type == ContextEventType.USER_SAID
        assert opened.resource_uri == "obsidian://project-plan"
        assert asked.actor == ContextEventActor.ASSISTANT
        assert answered.correlation_id == "q1"

    def test_filtering_by_type_actor_context_and_correlation(self):
        """Test event log indexes by common lookup dimensions."""
        log = ContextEventLog(session_id="abc123")
        log.record(
            ContextEventType.ASSISTANT_ASKED,
            "Question",
            actor=ContextEventActor.ASSISTANT,
            context_item_ids=["ctx1"],
            correlation_id="turn1",
        )
        log.record(
            ContextEventType.USER_ANSWERED,
            "Answer",
            actor=ContextEventActor.USER,
            context_item_ids=["ctx1"],
            correlation_id="turn1",
        )

        assert len(log.get_by_type(ContextEventType.ASSISTANT_ASKED)) == 1
        assert len(log.get_by_actor(ContextEventActor.USER)) == 1
        assert len(log.get_by_context_item("ctx1")) == 2
        assert len(log.get_by_correlation("turn1")) == 2

    def test_prompt_timeline_handles_empty_and_recent_events(self):
        """Test timeline prompt section."""
        log = ContextEventLog(session_id="abc123")

        assert log.to_prompt_timeline() == "Recent workspace events: none"

        log.record_user_said("First")
        log.record_user_said("Second")

        timeline = log.to_prompt_timeline(max_events=1)

        assert "Recent workspace events:" in timeline
        assert "Second" in timeline
        assert "First" not in timeline
