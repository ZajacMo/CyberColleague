"""CyberColleague Agent — self-contained CodeAct-based execution.

Uses the CodeActActor (transferred from UnifyAI) instead of the
previously-stubbed Hermes AIAgent import.  No external runtime
dependency — just a configured LLM and the primitives API.
"""

from __future__ import annotations

import json
from typing import Any

from cybercolleague.config import get_settings
from cybercolleague.meeting.state import MeetingState, MeetingStatus

from .chat import ChatMessage, default_chat_model
from .code_act import CodeActActor, CodeActConfig, Primitives


class CyberColleagueAgent:
    """Meeting-aware agent that delegates to CodeActActor.

    Previously wrapped Hermes AIAgent (``from run_agent import AIAgent``),
    which required a separate Hermes installation at ``/opt/hermes``.
    The CodeActActor is self-contained — it needs only a configured LLM
    and the primitives API, both of which are already available.
    """

    def __init__(self):
        self.settings = get_settings()
        self.state = MeetingState()
        self._chat_model = default_chat_model()
        self._primitives = Primitives()
        self._actor = CodeActActor(
            llm_call=self._llm_call,
            primitives=self._primitives,
            config=CodeActConfig(
                model=getattr(self.settings, "llm_model", "kimi-for-coding"),
                max_turns=15,
            ),
        )

    # ── LLM call adapter ──────────────────────────────────────────

    async def _llm_call(self, prompt: str) -> str:
        """Bridge between CodeActActor's sync-ish LLM interface and our ChatModel."""
        messages = [ChatMessage(role="user", content=prompt)]
        try:
            return await self._chat_model.chat(messages)
        except Exception:
            return ""

    # ── Public API ─────────────────────────────────────────────────

    async def process(
        self,
        user_message: str,
        system_prompt: str = "",
        context: dict[str, Any] | None = None,
    ) -> str:
        """Process a message through CodeActActor.

        Args:
            user_message: The user's message.
            system_prompt: System prompt for this turn.
            context: Additional context (transcript, decisions, etc.).

        Returns:
            Agent response string.
        """
        enriched = self._enrich_prompt(user_message, context)

        try:
            history = await self._actor.run(enriched, context=system_prompt)
            if history and history[-1].result.ok:
                return str(history[-1].result.value or history[-1].result.text)
            if history:
                return history[-1].result.text
            return "Agent produced no output."
        except Exception as exc:
            return f"Agent error: {exc}"

    def _enrich_prompt(
        self,
        message: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        """Enrich user message with meeting context."""
        parts = [message]
        if context:
            if "transcript" in context:
                parts.append(f"\n[会议转录]\n{context['transcript']}")
            if "decisions" in context:
                parts.append(
                    f"\n[已做决策]\n{json.dumps(context['decisions'], ensure_ascii=False)}"
                )
            if "action_items" in context:
                parts.append(
                    f"\n[待办事项]\n{json.dumps(context['action_items'], ensure_ascii=False)}"
                )
        return "\n".join(parts)

    # ── Meeting state delegation ───────────────────────────────────

    @property
    def status(self) -> MeetingStatus:
        return self.state.status

    def transition(self, new_status: MeetingStatus) -> None:
        self.state.transition(new_status)

    def add_transcript(self, text: str, speaker: str = "unknown") -> None:
        self.state.add_utterance(text, speaker)

    def add_decision(self, text: str) -> None:
        self.state.add_decision(text)

    def add_action_item(self, text: str, assignee: str = "") -> None:
        self.state.add_action_item(text, assignee)
