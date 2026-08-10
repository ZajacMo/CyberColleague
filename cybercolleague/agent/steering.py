"""Steerable execution — pause, resume, interject, and stop running tasks.

Adapted from UnifyAI's ``SteerableToolHandle`` + ``AsyncToolLoopHandle``
(``unify/common/async_tool_loop.py``): every long-running operation returns a
handle with `ask`, `interject`, `pause`, `resume`, and `stop` methods.
Steering propagates through nested operations via mirror messages so the
user can course-correct without aborting and restarting.

Wire bridge commands (``execution_pause``, ``execution_resume``,
``execution_interject``) to these handles so the frontend can steer live
execution from the CyberColleague settings page.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable, Coroutine

logger = logging.getLogger(__name__)


# ── Handle Protocol ────────────────────────────────────────────────────


class ExecutionState(Enum):
    IDLE = auto()
    RUNNING = auto()
    PAUSED = auto()
    STOPPING = auto()
    COMPLETED = auto()
    FAILED = auto()


@dataclass
class SteeringEvent:
    """A steering action recorded for transparency in the transcript."""

    action: str  # pause | resume | interject | stop | ask
    message: str = ""
    timestamp: str = ""
    response: str = ""


class SteerableHandle(ABC):
    """Protocol for steering a running operation.

    Every long-running agent operation returns a handle implementing this
    interface. The frontend (via bridge commands) or coordinator can call
    these methods to steer execution without aborting.
    """

    @abstractmethod
    async def pause(self) -> None:
        """Pause execution at the next safe boundary."""

    @abstractmethod
    async def resume(self) -> None:
        """Resume paused execution."""

    @abstractmethod
    async def interject(self, message: str) -> None:
        """Inject a user message into the running execution context."""

    @abstractmethod
    async def ask(self, question: str) -> str:
        """Ask a question against the current execution state, return answer."""

    @abstractmethod
    async def stop(self, reason: str = "") -> None:
        """Stop execution gracefully."""

    @abstractmethod
    async def result(self) -> Any:
        """Wait for execution to complete and return the final result."""

    @property
    @abstractmethod
    def state(self) -> ExecutionState: ...

    @property
    @abstractmethod
    def events(self) -> list[SteeringEvent]: ...


# ── Async Execution Handle ─────────────────────────────────────────────


class AsyncExecutionHandle(SteerableHandle):
    """Concrete handle wrapping an asyncio.Task with steering controls.

    Uses three synchronization primitives — matching UnifyAI's pattern:
    - ``_interject_queue``: asyncio.Queue for user messages injected mid-execution
    - ``_pause_event``: asyncio.Event — set = running, cleared = paused
    - ``_stop_event``: asyncio.Event — signals graceful termination
    """

    def __init__(self, label: str = ""):
        self.label = label
        self._task: asyncio.Task[Any] | None = None
        self._interject_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # start in "running" state
        self._stop_event = asyncio.Event()
        self._state = ExecutionState.IDLE
        self._steering_events: list[SteeringEvent] = []
        self._result: Any = None
        self._error: str = ""

    # ── Steering API ───────────────────────────────────────────────

    async def pause(self) -> None:
        """Pause at the next check_pause() call in the worker coroutine."""
        if self._state != ExecutionState.RUNNING:
            return
        self._state = ExecutionState.PAUSED
        self._pause_event.clear()
        self._record("pause")
        logger.info("Execution paused: %s", self.label)

    async def resume(self) -> None:
        """Resume paused execution."""
        if self._state != ExecutionState.PAUSED:
            return
        self._state = ExecutionState.RUNNING
        self._pause_event.set()
        self._record("resume")
        logger.info("Execution resumed: %s", self.label)

    async def interject(self, message: str) -> None:
        """Inject a message into the execution context.

        The worker coroutine yields these messages through
        ``check_interject()`` and can incorporate them into the
        current turn's reasoning.
        """
        await self._interject_queue.put({"type": "interject", "message": message})
        self._record("interject", message)

    async def ask(self, question: str) -> str:
        """Ask a question about current execution state.

        Returns a text summary of the current state. This is a
        lightweight inspection — for deeper introspection, the LLM
        would re-read the task context.
        """
        self._record("ask", question)
        state_summary = {
            "state": self._state.name,
            "label": self.label,
            "steering_events": len(self._steering_events),
        }
        return f"Execution '{self.label}' is {self._state.name}. " f"Details: {state_summary}"

    async def stop(self, reason: str = "") -> None:
        """Signal graceful stop. The worker checks ``should_stop()``."""
        if self._state in {ExecutionState.COMPLETED, ExecutionState.FAILED}:
            return
        self._state = ExecutionState.STOPPING
        self._stop_event.set()
        self._pause_event.set()  # unpause so it can observe the stop signal
        self._record("stop", reason)
        logger.info("Execution stopping: %s — %s", self.label, reason)

    async def result(self) -> Any:
        """Wait for the task to finish and return its result."""
        if self._task is None:
            return None
        try:
            return await self._task
        except asyncio.CancelledError:
            return None

    # ── Worker API (called inside the coroutine being steered) ─────

    async def check_pause(self) -> None:
        """Call this at safe boundaries inside the worker to yield for pause."""
        await self._pause_event.wait()

    def should_stop(self) -> bool:
        """Call this in worker loops to check for stop signal."""
        return self._stop_event.is_set()

    async def check_interject(self) -> str | None:
        """Poll for an injected message. Returns None if queue is empty."""
        try:
            msg = self._interject_queue.get_nowait()
            return msg.get("message", "")
        except asyncio.QueueEmpty:
            return None

    async def drain_interjections(self) -> list[str]:
        """Collect all pending interjections at once."""
        messages: list[str] = []
        while True:
            msg = await self.check_interject()
            if msg is None:
                break
            messages.append(msg)
        return messages

    # ── Lifecycle ──────────────────────────────────────────────────

    def attach(self, task: asyncio.Task[Any]) -> None:
        """Attach an asyncio.Task and begin tracking it."""
        self._task = task
        self._state = ExecutionState.RUNNING

    def mark_completed(self, result: Any = None) -> None:
        self._result = result
        self._state = ExecutionState.COMPLETED

    def mark_failed(self, error: str = "") -> None:
        self._error = error
        self._state = ExecutionState.FAILED

    def cancel(self) -> None:
        """Force-cancel the underlying task."""
        if self._task and not self._task.done():
            self._task.cancel()
        self._state = ExecutionState.COMPLETED

    # ── Properties ─────────────────────────────────────────────────

    @property
    def state(self) -> ExecutionState:
        return self._state

    @property
    def events(self) -> list[SteeringEvent]:
        return list(self._steering_events)

    @property
    def is_active(self) -> bool:
        return self._state in {ExecutionState.RUNNING, ExecutionState.PAUSED}

    # ── Internal ───────────────────────────────────────────────────

    def _record(self, action: str, message: str = "") -> None:
        from datetime import datetime, timezone

        self._steering_events.append(
            SteeringEvent(
                action=action,
                message=message,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        )


# ── Handle Registry ────────────────────────────────────────────────────


class HandleRegistry:
    """Thread-safe registry of active execution handles.

    The bridge looks up handles by task_id to route steering commands
    (pause, resume, interject) from the frontend to the right worker.
    """

    def __init__(self):
        self._handles: dict[str, AsyncExecutionHandle] = {}
        self._lock = asyncio.Lock()

    async def register(self, task_id: str, handle: AsyncExecutionHandle) -> None:
        async with self._lock:
            self._handles[task_id] = handle

    async def unregister(self, task_id: str) -> None:
        async with self._lock:
            self._handles.pop(task_id, None)

    async def get(self, task_id: str) -> AsyncExecutionHandle | None:
        async with self._lock:
            return self._handles.get(task_id)

    async def list_active(self) -> dict[str, ExecutionState]:
        async with self._lock:
            return {tid: h.state for tid, h in self._handles.items()}

    async def pause_all(self) -> None:
        async with self._lock:
            for handle in self._handles.values():
                await handle.pause()

    async def resume_all(self) -> None:
        async with self._lock:
            for handle in self._handles.values():
                await handle.resume()


# Singleton registry for the process
_registry: HandleRegistry | None = None


def get_handle_registry() -> HandleRegistry:
    global _registry
    if _registry is None:
        _registry = HandleRegistry()
    return _registry
