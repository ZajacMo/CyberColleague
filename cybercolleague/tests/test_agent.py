"""Tests for CyberColleagueAgent (Hermes-backed)."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Check if Hermes is available before importing agent
HERMES_AVAILABLE = False
try:
    hermes_root = Path("/opt/hermes")
    if str(hermes_root) not in sys.path:
        sys.path.insert(0, str(hermes_root))
    import run_agent  # noqa: F401
    HERMES_AVAILABLE = True
except Exception:
    pass

from cybercolleague.agent.core import CyberColleagueAgent
from cybercolleague.meeting.state import MeetingStatus


@pytest.mark.skipif(not HERMES_AVAILABLE, reason="Hermes not installed at /opt/hermes")
class TestCyberColleagueAgent:
    """Test CyberColleagueAgent wrapping Hermes AIAgent."""

    @pytest.fixture
    def agent(self):
        """Create agent instance."""
        return CyberColleagueAgent()

    def test_initialization(self, agent):
        """Test agent initializes with Hermes."""
        assert agent is not None
        assert agent.status == MeetingStatus.IDLE
        assert agent._agent is not None  # Hermes AIAgent

    @pytest.mark.asyncio
    async def test_chat(self, agent):
        """Test basic chat through Hermes."""
        response = await agent.process("你好，请简短回复")
        assert isinstance(response, str)
        assert len(response) > 0

    @pytest.mark.asyncio
    async def test_tool_call(self, agent):
        """Test tool calling through Hermes."""
        import os

        test_file = "/tmp/test_cc_tool.txt"
        response = await agent.process(
            f"请用 write_file 工具创建 {test_file}，内容 Test tool execution"
        )
        assert "已写入" in response or "创建" in response
        
        # Verify file
        assert os.path.exists(test_file)
        with open(test_file) as f:
            assert "Test tool execution" in f.read()

    def test_state_management(self, agent):
        """Test meeting state transitions."""
        # Valid: IDLE → CONNECTING → JOINED
        agent.transition(MeetingStatus.CONNECTING)
        assert agent.status == MeetingStatus.CONNECTING
        
        agent.transition(MeetingStatus.JOINED)
        assert agent.status == MeetingStatus.JOINED

        agent.add_transcript("测试发言", "测试用户")
        assert len(agent.state.transcript) == 1

        agent.add_decision("测试决策")
        assert len(agent.state.decisions) == 1
        
        agent.add_action_item("测试待办", "测试负责人")
        assert len(agent.state.action_items) == 1
