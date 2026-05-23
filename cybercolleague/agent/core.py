"""Agent core with LLM and tool calling.

Supports both OpenAI-compatible and Anthropic Messages API formats.
Kimi Coding API uses Anthropic format at https://api.kimi.com/coding
"""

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

    def _is_kimi_coding(self) -> bool:
        """Check if using Kimi Coding API (Anthropic format)."""
        return "api.kimi.com/coding" in self.settings.llm_base_url

    async def process(self, user_message: str, system_prompt: str = "") -> str:
        """Process user message with LLM and tool calling.

        Args:
            user_message: The user's input
            system_prompt: System context

        Returns:
            Agent's response text
        """
        if self._is_kimi_coding():
            return await self._process_anthropic(user_message, system_prompt)
        else:
            return await self._process_openai(user_message, system_prompt)

    async def _process_openai(self, user_message: str, system_prompt: str) -> str:
        """Process using OpenAI-compatible API."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_message})

        max_iterations = 10
        for i in range(max_iterations):
            logger.info("LLM call (OpenAI)", iteration=i + 1)

            response = await self._call_openai(messages)

            if response.get("tool_calls"):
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
                return response.get("content", "")

        return "Reached maximum iterations"

    def _normalize_base_url(self, url: str) -> str:
        """Normalize base URL — strip /v1 suffix for Anthropic SDK.
        
        The anthropic SDK automatically appends /v1/messages internally,
        so we should not include /v1 in the base_url.
        """
        url = url.rstrip("/")
        if url.endswith("/v1"):
            url = url[:-3]
        return url

    async def _process_anthropic(self, user_message: str, system_prompt: str) -> str:
        """Process using Anthropic Messages API (for Kimi Coding)."""
        from anthropic import Anthropic

        client = Anthropic(
            api_key=self.settings.llm_api_key,
            base_url=self._normalize_base_url(self.settings.llm_base_url),
        )

        messages = [{"role": "user", "content": user_message}]

        max_iterations = 10
        for i in range(max_iterations):
            logger.info("LLM call (Anthropic/Kimi)", iteration=i + 1)

            kwargs = {
                "model": self.settings.llm_model,
                "max_tokens": 4096,
                "messages": messages,
            }
            if system_prompt:
                kwargs["system"] = system_prompt

            # Convert tools to Anthropic format
            tools = self._convert_tools_to_anthropic()
            if tools:
                kwargs["tools"] = tools

            response = client.messages.create(**kwargs)

            content_text = ""
            tool_calls = []

            for block in response.content:
                if block.type == "text":
                    content_text += block.text
                elif block.type == "tool_use":
                    tool_calls.append({
                        "id": block.id,
                        "name": block.name,
                        "arguments": block.input,
                    })

            if tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": response.content,
                })

                for tc in tool_calls:
                    result = await self._execute_tool(tc)
                    messages.append({
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": tc["id"],
                                "content": json.dumps(result),
                            }
                        ],
                    })
            else:
                return content_text

        return "Reached maximum iterations"

    def _convert_tools_to_anthropic(self) -> list[dict]:
        """Convert OpenAI-format tools to Anthropic format."""
        openai_tools = self.get_tool_schemas()
        anthropic_tools = []
        for tool in openai_tools:
            func = tool["function"]
            anthropic_tools.append({
                "name": func["name"],
                "description": func["description"],
                "input_schema": func["parameters"],
            })
        return anthropic_tools

    async def _call_openai(self, messages: list[dict]) -> dict:
        """Call OpenAI-compatible LLM API."""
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

            if asyncio.iscoroutinefunction(tool_fn):
                result = await tool_fn(**args)
            else:
                result = tool_fn(**args)

            return {"result": result}
        except Exception as e:
            logger.exception("Tool execution failed")
            return {"error": str(e)}
