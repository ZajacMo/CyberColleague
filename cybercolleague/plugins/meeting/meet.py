"""Google Meet plugin."""

from __future__ import annotations

from typing import Any, Callable

from structlog import get_logger

from .base import MeetingConnection, MeetingPlugin

logger = get_logger(__name__)


class GoogleMeetPlugin(MeetingPlugin):
    """Google Meet integration."""

    @property
    def name(self) -> str:
        return "meet"

    @property
    def platform(self) -> str:
        return "meet"

    async def join(self, meeting_url: str, display_name: str = "CyberColleague") -> MeetingConnection:
        """Join a Google Meet."""
        logger.info("Joining Google Meet", url=meeting_url)

        return MeetingConnection(
            meeting_id="",
            join_url=meeting_url,
            metadata={"platform": "meet"},
        )

    async def leave(self, connection: MeetingConnection) -> None:
        """Leave the meeting."""
        logger.info("Leaving Google Meet")

    def on_audio_frame(self, connection: MeetingConnection, callback: Callable[[bytes], None]) -> None:
        """Register audio frame callback."""
        pass

    def on_chat_message(self, connection: MeetingConnection, callback: Callable[[str, str], None]) -> None:
        """Register chat message callback."""
        pass

    async def send_chat(self, connection: MeetingConnection, text: str) -> None:
        """Send chat message."""
        pass

    async def send_audio(self, connection: MeetingConnection, audio: bytes) -> None:
        """Send audio to the meeting."""
        pass
