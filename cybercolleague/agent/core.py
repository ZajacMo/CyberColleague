"""Agent core with LLM and tool calling."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx
from structlog import get_logger

from cybercolleague.config import get_settings

logger = get_logger(__name__)


class MeetingAgent:
    """Agent that processes meeting input and executes tools."""

    def __init__(self):
        self.settings = get_settings()
        self.tools: dict[str, Any] = {}
        self._register_tools()

    def _register_tools(self):
        """Register available tools."""
        from cybercolleague.tools.file_tools import read_file, write_file
        from cybercolleague.tools.shell_tools import shell_exec
        from cybercolleague.tools.web_tools import http_request
        from cybercolleague.tools.notify_tools import send_slack_message
        from cybercolleague.tools.screen_tools import capture_screen

        self.tools = {
            "read_file": read_file,
            "write_file": write_file,
            "shell_exec": shell_exec,
            "http_request": http_request,
            "send_slack_message": send_slack_message,
            "capture_screen": capture_screen,
        }

    def get_tool_schemas(self) -> list[dict]:
        """Get OpenAI-compatible tool schemas."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read content from a file",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                        },
                        "required": ["path"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "write_file",
                    "description": "Write content to a file",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                            "content": {"type": "string", "description": "File content"},
                        },
                        "required": ["path", "content"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "shell_exec",
                    "description": "Execute a shell command",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {"type": "string", "description": "Shell command"},
                            "timeout": {"type": "integer", "description": "Timeout in seconds", "default": 30},
                        },
                        "required": ["command"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "http_request",
                    "description": "Make an HTTP request",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"]},
                            "url": {"type": "string"},
                            "headers": {"type": "object"},
                            "body": {"type": "string"},
                        },
                        "required": ["method", "url"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "send_slack_message",
                    "description": "Send a message to Slack",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "channel": {"type": "string", "description": "Slack channel ID"},
                            "text": {"type": "string", "description": "Message text"},
                        },
                        "required": ["channel", "text"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "capture_screen",
                    "description": "Capture the screen or a browser page",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string", "description": "URL to capture (optional)"},
                        },
                    },
                },
            },
        ]

    async def process(self, user_message: str, system_prompt: str = "") -> str:
        """Process user message with LLM and tool calling.

        Args:
            user_message: The user's input
            system_prompt: System context

        Returns:
            Agent's response text
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_message})

        max_iterations = 10
        for i in range(max_iterations):
            logger.info("LLM call", iteration=i + 1)

            response = await self._call_llm(messages)

            if response.get("tool_calls"):
                # Execute tools
                messages.append({
                    "role": "assistant",
                    "content": response.get("content", ""),
                    "tool_calls": response["tool_calls"],
                })

                for tool_call in response["tool_calls"]:
                    result = await self._execute_tool(tool_call)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call["id"],
                        "content": json.dumps(result),
                    })
            else:
                # Final response
                return response.get("content", "")

        return "Reached maximum iterations"

    async def _call_llm(self, messages: list[dict]) -> dict:
        """Call LLM API."""
        settings = self.settings

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{settings.llm_base_url}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "messages": messages,
                    "tools": self.get_tool_schemas(),
                    "tool_choice": "auto",
                    "temperature": 0.7,
                },
            )
            response.raise_for_status()
            data = response.json()

            choice = data["choices"][0]
            message = choice["message"]

            return {
                "content": message.get("content", ""),
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "name": tc["function"]["name"],
                        "arguments": json.loads(tc["function"]["arguments"]),
                    }
                    for tc in (message.get("tool_calls") or [])
                ],
            }

    async def _execute_tool(self, tool_call: dict) -> dict:
        """Execute a tool call."""
        name = tool_call["name"]
        args = tool_call["arguments"]

        logger.info("Executing tool", name=name, args=args)

        if name not in self.tools:
            return {"error": f"Unknown tool: {name}"}

        try:
            import asyncio
            tool_fn = self.tools[name]

            # Handle both sync and async tools
            if asyncio.iscoroutinefunction(tool_fn):
                result = await tool_fn(**args)
            else:
                result = tool_fn(**args)

            return {"result": result}
        except Exception as e:
            logger.exception("Tool execution failed")
            return {"error": str(e)}
