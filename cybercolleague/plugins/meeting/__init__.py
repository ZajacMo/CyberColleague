"""Meeting platform plugins."""

from .base import MeetingPlugin, MeetingConnection
from .zoom import ZoomMeetingPlugin
from .teams import TeamsMeetingPlugin
from .meet import GoogleMeetPlugin

__all__ = [
    "MeetingPlugin",
    "MeetingConnection",
    "ZoomMeetingPlugin",
    "TeamsMeetingPlugin",
    "GoogleMeetPlugin",
]
