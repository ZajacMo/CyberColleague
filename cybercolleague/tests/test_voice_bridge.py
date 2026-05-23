"""Tests for voice bridge."""

import pytest

from cybercolleague.meeting.state import MeetingState
from cybercolleague.voice.bridge import VoiceAgentBridge


class TestVoiceAgentBridge:
    """Test voice agent bridge."""

    @pytest.fixture
    def bridge(self):
        state = MeetingState()
        # Mock agent
        agent = None
        return VoiceAgentBridge(agent=agent, meeting_state=state)

    def test_is_addressed(self, bridge):
        """Test address detection."""
        assert bridge._is_addressed("CyberColleague, what do you think?")
        assert bridge._is_addressed("赛博同事，请帮忙")
        assert bridge._is_addressed("你能查一下吗")
        assert not bridge._is_addressed("Let's discuss the budget")

    def test_add_utterance(self, bridge):
        """Test adding utterance to meeting state."""
        # This would be called by STT
        assert len(bridge._meeting_state.transcript) == 0

    def test_meeting_context_building(self, bridge):
        """Test context building."""
        bridge._meeting_state.title = "Test Meeting"
        bridge._meeting_state.add_utterance("Alice", "Hello")

        prompt = bridge._context.build_system_prompt()
        assert "CyberColleague" in prompt
        assert "Test Meeting" in prompt
        assert "Alice" in prompt
