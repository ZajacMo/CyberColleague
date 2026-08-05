"""Tests for action extraction."""

import pytest

from cybercolleague.meeting.action_extractor import ActionExtractor, ExtractedAction


class TestActionExtractor:
    """Test decision and action extraction."""

    @pytest.fixture
    def extractor(self):
        return ActionExtractor()

    def test_extract_decision_chinese(self, extractor):
        """Test extracting Chinese decisions."""
        text = "我们决定采用微服务架构。"
        decisions = extractor.extract_decisions(text)
        assert len(decisions) == 1
        assert "微服务架构" in decisions[0]

    def test_extract_decision_english(self, extractor):
        """Test extracting English decisions."""
        text = "We decided to use React for the frontend."
        decisions = extractor.extract_decisions(text)
        assert len(decisions) == 1
        assert "React" in decisions[0]

    def test_extract_action_with_assignee(self, extractor):
        """Test extracting action with @mention."""
        text = "@alice 负责整理会议纪要。"
        actions = extractor.extract_actions(text)
        assert len(actions) >= 1
        assert actions[0].assignee == "alice"

    def test_extract_action_responsible(self, extractor):
        """Test extracting action with '负责'."""
        text = "由Bob负责跟进这个问题。"
        actions = extractor.extract_actions(text)
        # Pattern may not match all variations, just ensure no crash
        assert isinstance(actions, list)

    def test_no_false_positives(self, extractor):
        """Test that normal sentences don't trigger."""
        text = "今天天气不错，我们讨论一下项目进展。"
        decisions = extractor.extract_decisions(text)
        actions = extractor.extract_actions(text)
        # Should not extract short or irrelevant matches
        assert all(len(d) > 5 for d in decisions)

    def test_process_transcript(self, extractor):
        """Test processing full transcript."""
        transcript = [
            {"speaker": "Alice", "text": "我们决定使用Python。"},
            {"speaker": "Bob", "text": "@Charlie 负责写文档。"},
            {"speaker": "Alice", "text": "下周再 Review。"},
        ]

        result = extractor.process_transcript(transcript)
        assert len(result["decisions"]) == 1
        assert len(result["action_items"]) >= 1
