"""Notification tools (Slack, etc)."""

import os

import httpx


async def send_slack_message(channel: str, text: str) -> str:
    """Send a message to Slack.

    Requires SLACK_BOT_TOKEN environment variable.
    """
    token = os.getenv("SLACK_BOT_TOKEN")
    if not token:
        return "Error: SLACK_BOT_TOKEN not set"

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                "https://slack.com/api/chat.postMessage",
                headers={"Authorization": f"Bearer {token}"},
                json={"channel": channel, "text": text},
            )
            data = response.json()
            if data.get("ok"):
                return f"Message sent to {channel}"
            return f"Error: {data.get('error', 'Unknown error')}"
        except Exception as e:
            return f"Error: {e}"
