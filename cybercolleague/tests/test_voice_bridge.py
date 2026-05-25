"""Tests for voice bridge."""

import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock

from cybercolleague.voice.bridge import VoiceAgentBridge
from cybercolleague.meeting.state import MeetingState


class TestVoiceAgentBridge:
    """Test voice bridge functionality."""

    @pytest.fixture
    def bridge(self):
        """Create bridge with mocked dependencies."""
        mock_agent = MagicMock()
        mock_agent.process = AsyncMock(return_value="Test response")
        state = MeetingState()
        return VoiceAgentBridge(agent=mock_agent, meeting_state=state)

    @pytest.mark.asyncio
    async def test_on_transcript(self, bridge):
        """Test processing transcript."""
        await bridge.on_transcript("Hello everyone", "Alice")
        # Should add to state
        assert len(bridge._meeting_state.transcript) == 1

    @pytest.mark.asyncio
    async def test_start_stop(self, bridge):
        """Test start/stop lifecycle."""
        await bridge.start()
        assert bridge._task is not None
        assert not bridge._task.done()
        
        await bridge.stop()
        # Task is cancelled but may not be None
        assert bridge._task is None or bridge._task.done()

    def test_is_addressed(self, bridge):
        """Test detection via internal method."""
        assert bridge._is_addressed("CyberColleague, what do you think?")
        assert bridge._is_addressed("Hey 赛博同事, 你怎么看?")
        assert not bridge._is_addressed("I think we should proceed")
