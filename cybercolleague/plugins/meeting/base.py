"""Base class for meeting platform plugins."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncIterator, Callable


@dataclass
class MeetingConnection:
    """Connection to a meeting."""

    meeting_id: str
    join_url: str
    audio_stream: Any | None = None
    video_stream: Any | None = None
    chat_stream: Any | None = None
    metadata: dict[str, Any] | None = None


class MeetingPlugin(ABC):
    """Base class for meeting platform integrations.

    Implementations should wrap SDKs like MeetingBaas.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Plugin name."""
        ...

    @property
    @abstractmethod
    def platform(self) -> str:
        """Platform identifier (zoom, teams, meet)."""
        ...

    @abstractmethod
    async def join(self, meeting_url: str, display_name: str = "CyberColleague") -> MeetingConnection:
        """Join a meeting.

        Args:
            meeting_url: The meeting URL or ID
            display_name: Name to display in the meeting

        Returns:
            MeetingConnection with streams
        """
        ...

    @abstractmethod
    async def leave(self, connection: MeetingConnection) -> None:
        """Leave a meeting."""
        ...

    @abstractmethod
    def on_audio_frame(self, connection: MeetingConnection, callback: Callable[[bytes], None]) -> None:
        """Register callback for audio frames (PCM 16kHz)."""
        ...

    @abstractmethod
    def on_chat_message(self, connection: MeetingConnection, callback: Callable[[str, str], None]) -> None:
        """Register callback for chat messages (sender, text)."""
        ...

    @abstractmethod
    async def send_chat(self, connection: MeetingConnection, text: str) -> None:
        """Send a chat message in the meeting."""
        ...

    @abstractmethod
    async def send_audio(self, connection: MeetingConnection, audio: bytes) -> None:
        """Send audio to the meeting (TTS output)."""
        ...

    async def health_check(self) -> bool:
        """Check if the plugin is healthy."""
        return True
