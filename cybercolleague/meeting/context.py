"""Meeting context builder for LLM prompts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .state import MeetingState


@dataclass
class MeetingContext:
    """Context passed to the LLM during a meeting."""

    state: MeetingState
    recent_transcript: list[dict[str, Any]]
    user_preferences: dict[str, Any]
    current_agenda_item: str = ""
    pending_questions: list[str] = None

    def __post_init__(self):
        if self.pending_questions is None:
            self.pending_questions = []

    def build_system_prompt(self) -> str:
        """Build the system prompt for the LLM."""
        parts = [
            "You are CyberColleague, an intelligent AI meeting assistant.",
            "You are currently participating in a meeting.",
            "",
            f"Meeting: {self.state.title or 'Untitled'}",
            f"Platform: {self.state.platform}",
            f"Participants: {', '.join(p.name for p in self.state.participants.values())}",
            "",
            "Your capabilities:",
            "1. Listen to the meeting and understand the context",
            "2. Answer questions when addressed",
            "3. Take notes and extract key decisions",
            "4. Identify action items and assignees",
            "5. Execute tasks when instructed (file operations, web search, etc.)",
            "6. Send summaries to designated channels after the meeting",
            "",
            "Rules:",
            "- Keep responses concise and professional",
            "- Only speak when addressed or when you have valuable input",
            "- Use tools when needed to complete tasks",
            "- Maintain a helpful but not intrusive presence",
        ]

        if self.current_agenda_item:
            parts.extend(["", f"Current agenda item: {self.current_agenda_item}"])

        if self.state.agenda:
            parts.extend(["", "Agenda:", *[f"- {item}" for item in self.state.agenda]])

        if self.recent_transcript:
            parts.extend([
                "",
                "Recent conversation:",
                *[
                    f"{u['speaker']}: {u['text']}"
                    for u in self.recent_transcript[-10:]
                ],
            ])

        return "\n".join(parts)

    def build_task_prompt(self, instruction: str) -> str:
        """Build a prompt for task execution during a meeting."""
        return f"""You are in a meeting. The user has given you a task:

{instruction}

Meeting context:
- Title: {self.state.title}
- Current participants: {', '.join(p.name for p in self.state.participants.values())}
- Recent discussion: {self._format_recent_context()}

Execute this task using the available tools. Report back concisely.
"""

    def _format_recent_context(self) -> str:
        """Format recent transcript for context."""
        recent = self.recent_transcript[-5:]
        return "\n".join(
            f"{u['speaker']}: {u['text']}" for u in recent
        )
