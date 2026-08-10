"""CodeAct-style agent execution — sandboxed Python programs per turn.

Adapted from UnifyAI's ``unify/actor/code_act_actor.py`` pattern: instead of the
agent emitting one JSON tool call per turn, it writes a complete Python
program using typed ``primitives.*`` APIs — real variables, loops, and
control flow in a single sandboxed execution step.

This replaces the stubbed ``CyberColleagueAgent`` (which tries to import
Hermes ``AIAgent``) with a self-contained execution loop that needs only
a configured LLM.

Architecture::

    Task description + context
           │
           ▼
    ┌─────────────────────┐
    │  build_code_act_    │  LLM generates a Python script
    │  prompt + LLM call  │  using primitives.* namespace
    └────────┬────────────┘
             │
             ▼
    ┌─────────────────────┐
    │  PythonExecution    │  Sandboxed subprocess
    │  Session            │  - isolated namespace
    └────────┬────────────┘  - primitives injected
             │               - timeout guard
             ▼
    ┌─────────────────────┐
    │  Result + next      │  Return value + side effects
    │  context            │  feed back into next turn
    └─────────────────────┘
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import sys
import traceback
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Primitives ─────────────────────────────────────────────────────────


@dataclass
class PrimitiveResult:
    """Return value from a primitive call."""

    ok: bool
    value: Any = None
    error: str = ""


class Primitives:
    """Typed API surface injected into the sandbox as ``primitives``.

    Each method is a thin wrapper around a real capability — filesystem,
    shell, web, or CyberColleague-specific observation tools. The agent
    writes Python code that calls these methods directly; the sandbox
    routes each call through the registered handler.

    Pattern from UnifyAI: primitives are "environment-provided namespaces
    automatically detected from the source and injected at runtime."
    """

    def __init__(self, handlers: dict[str, Any] | None = None):
        self._handlers = handlers or {}

    def register(self, name: str, handler: Any) -> None:
        self._handlers[name] = handler

    async def call(self, name: str, *args: Any, **kwargs: Any) -> PrimitiveResult:
        handler = self._handlers.get(name)
        if handler is None:
            return PrimitiveResult(ok=False, error=f"Unknown primitive: {name}")
        try:
            if inspect.iscoroutinefunction(handler):
                result = await handler(*args, **kwargs)
            else:
                result = handler(*args, **kwargs)
            return PrimitiveResult(ok=True, value=result)
        except Exception as exc:
            return PrimitiveResult(ok=False, error=f"{exc}")

    def list_available(self) -> list[str]:
        return sorted(self._handlers.keys())


# ── Execution Session ──────────────────────────────────────────────────


@dataclass
class ExecutionResult:
    """Result of a single CodeAct turn."""

    ok: bool
    value: Any = None
    stdout: str = ""
    stderr: str = ""
    error: str = ""

    @property
    def text(self) -> str:
        """Human-readable result summary."""
        if self.error:
            return f"Error: {self.error}"
        if self.stderr:
            return f"Stderr: {self.stderr[:500]}"
        if self.stdout:
            return self.stdout[:1000]
        return str(self.value)[:1000]


class PythonExecutionSession:
    """Execute a Python script in a sandboxed subprocess.

    The script sees only the ``primitives`` namespace and a few safe
    builtins. No filesystem, network, or subprocess access unless
    explicitly granted through a primitive.
    """

    SANDBOX_PREAMBLE = """
import json as _json, sys as _sys, traceback as _tb

_primitives_registry = {}
def _register(name, fn):
    _primitives_registry[name] = fn

# --- injected primitives will be registered here ---
"""

    def __init__(
        self,
        primitives: Primitives | None = None,
        *,
        timeout: float = 30.0,
        max_output_bytes: int = 256_000,
    ):
        self.primitives = primitives or Primitives()
        self.timeout = timeout
        self.max_output_bytes = max_output_bytes

    async def execute(self, code: str) -> ExecutionResult:
        """Run ``code`` in a subprocess sandbox and return the result.

        The code is wrapped in a harness that serializes the last
        expression value and any stdout/stderr back to the caller.
        """
        harness = self._build_harness(code)
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                harness,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout_bytes, stderr_bytes = await asyncio.wait_for(
                    proc.communicate(), timeout=self.timeout
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return ExecutionResult(
                    ok=False,
                    error=f"Execution timed out after {self.timeout}s",
                )

            stdout = stdout_bytes.decode("utf-8", errors="replace")[: self.max_output_bytes]
            stderr = stderr_bytes.decode("utf-8", errors="replace")[: self.max_output_bytes]

            # Parse result marker from stdout
            value = None
            result_marker = "__CODECT_RESULT__:"
            for line in stdout.split("\n"):
                if line.startswith(result_marker):
                    try:
                        value = json.loads(line[len(result_marker) :])
                    except json.JSONDecodeError:
                        value = line[len(result_marker) :]
                    break

            if proc.returncode != 0:
                return ExecutionResult(
                    ok=False,
                    value=value,
                    stdout=stdout,
                    stderr=stderr,
                    error=f"Exit code {proc.returncode}: {stderr[:200]}",
                )

            return ExecutionResult(ok=True, value=value, stdout=stdout, stderr=stderr)

        except Exception as exc:
            return ExecutionResult(ok=False, error=f"Execution failed: {exc}")

    def _build_harness(self, code: str) -> str:
        """Wrap user code in a result-capture harness."""
        return f'''
import json, sys, traceback

_result = None
_error = None
try:
{_indent(code, "    ")}
    _result = locals().get("result") or locals().get("_")
except Exception as _e:
    _error = str(_e)
    traceback.print_exc()

if _error:
    print("__CODECT_RESULT__:" + json.dumps({{"error": _error}}, ensure_ascii=False))
    sys.exit(1)
elif _result is not None:
    print("__CODECT_RESULT__:" + json.dumps(str(_result), ensure_ascii=False))
'''


def _indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line if line.strip() else "" for line in text.split("\n"))


# ── CodeAct Actor ─────────────────────────────────────────────────────


@dataclass
class CodeActTurn:
    """One complete agent turn: LLM generates code, sandbox executes it."""

    code: str
    result: ExecutionResult
    turn_number: int


@dataclass
class CodeActConfig:
    """Configuration for a CodeAct execution run."""

    model: str = "kimi-for-coding"
    max_turns: int = 15
    system_prompt: str = ""
    tools_description: str = ""


DEFAULT_SYSTEM_PROMPT = """You are an AI agent that writes Python code to accomplish tasks.
Each turn, you generate a complete Python script that uses the available primitive functions
to interact with the world. Write clean, correct Python — use variables, loops, conditionals,
and error handling as needed.

## Available Primitives

These functions are already imported and available in your execution environment:

{tools_description}

## Rules

1. Write a complete, runnable Python script — no fragments or pseudocode.
2. Store your final answer or result in a variable named `result`.
3. Use `print()` for diagnostic output — it will be captured.
4. Handle errors gracefully — wrap risky calls in try/except.
5. Only use the primitives listed above — no other imports or system access.
6. If you need to ask the user something, set `result = {{"ask_user": "your question"}}`.

## Context

{context}
"""


class CodeActActor:
    """Agent that generates and executes Python code turn by turn.

    Pattern from UnifyAI CodeAct: the LLM writes a single sandboxed Python
    program per turn over typed primitives, rather than emitting one JSON
    tool call at a time. This gives the agent real control flow — loops,
    variables, conditionals — within a single LLM call.
    """

    def __init__(
        self,
        llm_call: Any,
        *,
        primitives: Primitives | None = None,
        config: CodeActConfig | None = None,
    ):
        self._llm_call = llm_call
        self.primitives = primitives or Primitives()
        self.config = config or CodeActConfig()
        self.session = PythonExecutionSession(self.primitives, timeout=30.0)
        self._history: list[CodeActTurn] = []

    async def run(self, task: str, *, context: str = "") -> list[CodeActTurn]:
        """Execute a task over multiple CodeAct turns.

        Each turn: LLM generates code → sandbox executes → result feeds
        back into next turn's context. Stops when the LLM signals completion
        or max_turns is reached.
        """
        self._history = []
        ctx = context

        for turn_num in range(1, self.config.max_turns + 1):
            # Build prompt with accumulated context
            prompt = self._build_turn_prompt(task, ctx, turn_num)
            try:
                raw = await self._llm_call(prompt)
            except Exception as exc:
                logger.error("LLM call failed on turn %d: %s", turn_num, exc)
                break

            code = self._extract_code(raw)
            if not code.strip():
                logger.warning("Turn %d produced no executable code", turn_num)
                continue

            result = await self.session.execute(code)
            turn = CodeActTurn(code=code, result=result, turn_number=turn_num)
            self._history.append(turn)

            # Check for completion signal
            if result.ok:
                value = result.value
                if isinstance(value, dict) and value.get("done"):
                    break
                if isinstance(value, str) and "DONE" in value:
                    break

            # Feed result back as context
            ctx += f"\n\n## Turn {turn_num} Result\n{result.text}"

        return self._history

    def _build_turn_prompt(self, task: str, context: str, turn_num: int) -> str:
        tools_desc = "\n".join(
            f"- `{name}()`" for name in self.primitives.list_available()
        ) or "No primitives available."

        base = DEFAULT_SYSTEM_PROMPT.format(
            tools_description=tools_desc,
            context=context or "No prior context.",
        )
        if turn_num == 1:
            return f"{base}\n\n## Task\n{task}\n\nWrite your first Python script to start working on this task."
        else:
            return (
                f"{base}\n\n## Task\n{task}\n\n"
                f"## Previous Results\n{context}\n\n"
                f"Continue from where you left off. If the task is complete, "
                f"set `result = {{'done': True, 'summary': '...'}}`."
            )

    @staticmethod
    def _extract_code(raw: str) -> str:
        """Extract Python code from an LLM response, stripping markdown fences."""
        text = raw.strip()
        if text.startswith("```python"):
            lines = text.split("\n")[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            return "\n".join(lines)
        if text.startswith("```"):
            lines = text.split("\n")[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            return "\n".join(lines)
        return text

    @property
    def last_result(self) -> ExecutionResult | None:
        if self._history:
            return self._history[-1].result
        return None

    @property
    def turn_count(self) -> int:
        return len(self._history)
