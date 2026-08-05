"""Extract decisions and action items from meeting transcript."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from structlog import get_logger

logger = get_logger(__name__)


@dataclass
class ExtractedAction:
    """An extracted action item."""

    text: str
    assignee: str = ""
    due: str = ""
    confidence: float = 0.0


class ActionExtractor:
    """Rule-based extractor for decisions and action items."""

    # Patterns for detecting decisions
    DECISION_PATTERNS = [
        r"(?:我们|大家)?(?:决定|确定|同意|通过|选择|采用)(?:了)?(.+?)[。；;]",
        r"(?:decision|decided|agreed|approved)\s+(?:to|on)\s+(.+?)[.;]",
        r"(?:结论|决议)(?:是)?[:：]\s*(.+?)[。；;]",
    ]

    # Patterns for detecting action items
    ACTION_PATTERNS = [
        r"(?:@?\w+)?[,，]?\s*(?:负责|跟进|处理|完成|准备|整理|发送|写|做)(.+?)[。；;]",
        r"(?:todo|action item|task)\s*[:：]\s*(.+?)[.;]",
        r"(?:@\w+)\s+(.+?)[。；;]",
    ]

    # Due date patterns
    DUE_PATTERNS = [
        r"(?:截止|期限|deadline|by)\s*[:：]\s*(.+?)[。；;]",
        r"(?:下周|明天|本周|今天|下周一|\d{1,2}月\d{1,2}日)",
    ]

    def extract_decisions(self, text: str) -> list[str]:
        """Extract decision statements from text."""
        decisions = []
        for pattern in self.DECISION_PATTERNS:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                decision = match.group(1).strip()
                if len(decision) > 5:  # Filter out noise
                    decisions.append(decision)
        return decisions

    def extract_actions(self, text: str, speaker: str = "") -> list[ExtractedAction]:
        """Extract action items from text."""
        actions = []
        for pattern in self.ACTION_PATTERNS:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                action_text = match.group(1).strip()
                if len(action_text) < 5:
                    continue

                # Try to find assignee
                assignee = self._extract_assignee(text, speaker)
                due = self._extract_due(text)

                actions.append(ExtractedAction(
                    text=action_text,
                    assignee=assignee,
                    due=due,
                    confidence=0.7,  # Rule-based confidence
                ))

        return actions

    def _extract_assignee(self, text: str, default: str = "") -> str:
        """Try to extract assignee from text."""
        # Look for @mentions
        mention_match = re.search(r"@(\w+)", text)
        if mention_match:
            return mention_match.group(1)

        # Look for "由...负责"
        responsible_match = re.search(r"由\s*(\w+)\s*负责", text)
        if responsible_match:
            return responsible_match.group(1)

        return default

    def _extract_due(self, text: str) -> str:
        """Try to extract due date from text."""
        for pattern in self.DUE_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip() if match.groups() else match.group(0)
        return ""

    def process_transcript(self, transcript: list[dict[str, Any]]) -> dict[str, Any]:
        """Process a full transcript and extract all actions/decisions."""
        all_decisions = []
        all_actions = []

        for entry in transcript:
            text = entry.get("text", "")
            speaker = entry.get("speaker", "")

            decisions = self.extract_decisions(text)
            all_decisions.extend(decisions)

            actions = self.extract_actions(text, speaker)
            all_actions.extend(actions)

        return {
            "decisions": list(set(all_decisions)),
            "action_items": [
                {
                    "text": a.text,
                    "assignee": a.assignee,
                    "due": a.due,
                }
                for a in all_actions
            ],
        }
