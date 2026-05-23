"""Zoom meeting plugin via MeetingBaas."""

from __future__ import annotations

from typing import Any, Callable

from structlog import get_logger

from cybercolleague.config import get_settings

from .base import MeetingConnection, MeetingPlugin

logger = get_logger(__name__)


class ZoomMeetingPlugin(MeetingPlugin):
    """Zoom meeting integration using MeetingBaas SDK."""

    def __init__(self):
        self._client = None
        self._callbacks: dict[str, list[Callable]] = {
            "audio": [],
            "chat": [],
        }

    @property
    def name(self) -> str:
        return "zoom"

    @property
    def platform(self) -> str:
        return "zoom"

    def _get_client(self):
        """Lazy init MeetingBaas client."""
        if self._client is None:
            try:
                from meetingbaas import MeetingBaasClient

                settings = get_settings()
                self._client = MeetingBaasClient(
                    api_key=settings.meetingbaas_api_key,
                )
            except ImportError:
                logger.error("meetingbaas package not installed")
                raise
        return self._client

    async def join(self, meeting_url: str, display_name: str = "CyberColleague") -> MeetingConnection:
        """Join a Zoom meeting."""
        logger.info("Joining Zoom meeting", url=meeting_url)

        try:
            client = self._get_client()

            # Create bot instance
            result = await client.create_bot(
                meeting_url=meeting_url,
                bot_name=display_name,
                # Request audio stream
                webhook_url=None,  # We'll poll or use websocket
            )

            connection = MeetingConnection(
                meeting_id=result.get("bot_id", ""),
                join_url=meeting_url,
                metadata=result,
            )

            logger.info("Zoom meeting joined", bot_id=connection.meeting_id)
            return connection

        except Exception:
            logger.exception("Failed to join Zoom meeting")
            raise

    async def leave(self, connection: MeetingConnection) -> None:
        """Leave the meeting."""
        logger.info("Leaving Zoom meeting", bot_id=connection.meeting_id)

        try:
            client = self._get_client()
            await client.stop_bot(connection.meeting_id)
        except Exception:
            logger.exception("Error leaving meeting")

    def on_audio_frame(self, connection: MeetingConnection, callback: Callable[[bytes], None]) -> None:
        """Register audio frame callback."""
        self._callbacks["audio"].append(callback)

        # TODO: Set up websocket or polling to receive audio frames
        # This depends on MeetingBaas' streaming API

    def on_chat_message(self, connection: MeetingConnection, callback: Callable[[str, str], None]) -> None:
        """Register chat message callback."""
        self._callbacks["chat"].append(callback)

    async def send_chat(self, connection: MeetingConnection, text: str) -> None:
        """Send chat message."""
        logger.debug("Sending chat", text=text[:50])
        # TODO: Implement via MeetingBaas API

    async def send_audio(self, connection: MeetingConnection, audio: bytes) -> None:
        """Send audio (TTS output) to meeting."""
        logger.debug("Sending audio", size=len(audio))
        # TODO: Implement via MeetingBaas API
