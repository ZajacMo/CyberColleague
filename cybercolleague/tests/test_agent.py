"""Tests for CyberColleagueAgent (CodeAct-backed, Hermes-free)."""

from unittest.mock import AsyncMock, patch

import pytest

from cybercolleague.agent.core import CyberColleagueAgent
from cybercolleague.meeting.state import MeetingStatus


class TestCyberColleagueAgent:
    """Test CyberColleagueAgent wrapping CodeActActor."""

    @pytest.fixture
    def agent(self):
        """Create agent instance with mocked LLM."""
        with patch("cybercolleague.agent.core.default_chat_model") as mock_model:
            mock_model.return_value.chat = AsyncMock(
                return_value="Agent response"
            )
            return CyberColleagueAgent()

    def test_initialization(self, agent):
        """Test agent initializes with CodeActActor."""
        assert agent is not None
        assert agent.status == MeetingStatus.IDLE
        assert agent._actor is not None

    @pytest.mark.asyncio
    async def test_process_basic(self, agent):
        """Test basic message processing."""
        response = await agent.process("Hello, please respond briefly")
        assert isinstance(response, str)
        assert len(response) > 0

    @pytest.mark.asyncio
    async def test_process_with_context(self, agent):
        """Test processing with enriched context."""
        response = await agent.process(
            "Evaluate this",
            context={
                "transcript": "Previous discussion about API design",
                "decisions": [{"topic": "auth", "choice": "JWT"}],
            },
        )
        assert isinstance(response, str)

    def test_state_management(self, agent):
        """Test meeting state transitions."""
        agent.transition(MeetingStatus.CONNECTING)
        assert agent.status == MeetingStatus.CONNECTING

        agent.transition(MeetingStatus.JOINED)
        assert agent.status == MeetingStatus.JOINED

        agent.add_transcript("Test utterance", "Test user")
        assert len(agent.state.transcript) == 1

        agent.add_decision("Test decision")
        assert len(agent.state.decisions) == 1

        agent.add_action_item("Test action item", "Test assignee")
        assert len(agent.state.action_items) == 1

    @pytest.mark.asyncio
    async def test_process_error_handling(self, agent):
        """Test error handling in process method."""
        agent._actor.run = AsyncMock(side_effect=RuntimeError("LLM down"))
        response = await agent.process("test")
        assert isinstance(response, str)
        assert "error" in response.lower()

    def test_enrich_prompt_empty_context(self, agent):
        """Test prompt enrichment with no context."""
        result = agent._enrich_prompt("hello")
        assert result == "hello"

    def test_enrich_prompt_with_context(self, agent):
        """Test prompt enrichment with full context."""
        result = agent._enrich_prompt(
            "Task",
            context={
                "transcript": "Meeting transcript",
                "decisions": [{"key": "val"}],
                "action_items": ["Do thing"],
            },
        )
        assert "Task" in result
        assert "Meeting transcript" in result
        assert "Do thing" in result
