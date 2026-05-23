"""Tests for meeting state machine."""

import pytest

from cybercolleague.meeting.state import MeetingState, MeetingStatus


class TestMeetingState:
    """Test meeting state transitions."""

    def test_initial_state(self):
        """Test initial state is IDLE."""
        state = MeetingState()
        assert state.status == MeetingStatus.IDLE
        assert state.id is not None

    def test_valid_transition(self):
        """Test valid state transition."""
        state = MeetingState()
        state.transition(MeetingStatus.CONNECTING)
        assert state.status == MeetingStatus.CONNECTING

        state.transition(MeetingStatus.JOINED)
        assert state.status == MeetingStatus.JOINED

    def test_invalid_transition(self):
        """Test invalid state transition raises error."""
        state = MeetingState()
        with pytest.raises(ValueError):
            state.transition(MeetingStatus.SPEAKING)

    def test_add_utterance(self):
        """Test adding utterances."""
        state = MeetingState()
        entry = state.add_utterance("Alice", "Hello everyone")

        assert len(state.transcript) == 1
        assert entry["speaker"] == "Alice"
        assert entry["text"] == "Hello everyone"
        assert "timestamp" in entry

    def test_add_decision(self):
        """Test recording decisions."""
        state = MeetingState()
        state.add_decision("Use Python for the project")
        assert len(state.decisions) == 1
        assert state.decisions[0] == "Use Python for the project"

    def test_add_action_item(self):
        """Test adding action items."""
        state = MeetingState()
        item = state.add_action_item(
            text="Write documentation",
            assignee="Bob",
            due="2024-12-01",
        )

        assert len(state.action_items) == 1
        assert item["text"] == "Write documentation"
        assert item["assignee"] == "Bob"
        assert item["status"] == "pending"

    def test_get_summary(self):
        """Test meeting summary generation."""
        state = MeetingState()
        state.platform = "zoom"
        state.title = "Test Meeting"
        state.add_utterance("Alice", "Hello")
        state.add_decision("Go with plan A")

        summary = state.get_summary()
        assert summary["platform"] == "zoom"
        assert summary["title"] == "Test Meeting"
        assert summary["utterance_count"] == 1
        assert len(summary["decisions"]) == 1

    def test_to_dict(self):
        """Test serialization."""
        state = MeetingState()
        state.transition(MeetingStatus.CONNECTING)
        state.transition(MeetingStatus.JOINED)
        data = state.to_dict()

        assert data["status"] == "JOINED"
        assert "id" in data
        assert "transcript" in data
