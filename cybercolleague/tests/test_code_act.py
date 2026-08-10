"""Tests for CodeAct actor, primitives, execution session, and steering."""

from __future__ import annotations

import asyncio

import pytest

from cybercolleague.agent.code_act import (
    CodeActActor,
    CodeActConfig,
    CodeActTurn,
    ExecutionResult,
    Primitives,
    PythonExecutionSession,
)
from cybercolleague.agent.steering import (
    AsyncExecutionHandle,
    ExecutionState,
    HandleRegistry,
    SteeringEvent,
)


# ── Primitives ─────────────────────────────────────────────────────────


class TestPrimitives:
    @pytest.mark.asyncio
    async def test_call_registered_handler(self):
        primitives = Primitives()
        primitives.register("echo", lambda x: x)
        result = await primitives.call("echo", "hello")
        assert result.ok
        assert result.value == "hello"

    @pytest.mark.asyncio
    async def test_call_unknown_primitive(self):
        primitives = Primitives()
        result = await primitives.call("nonexistent")
        assert not result.ok
        assert "Unknown primitive" in result.error

    @pytest.mark.asyncio
    async def test_call_handler_that_raises(self):
        primitives = Primitives()

        def failing():
            raise ValueError("boom")

        primitives.register("fail", failing)
        result = await primitives.call("fail")
        assert not result.ok
        assert "boom" in result.error

    @pytest.mark.asyncio
    async def test_call_async_handler(self):
        primitives = Primitives()

        async def delayed(x: str) -> str:
            await asyncio.sleep(0.01)
            return f"got {x}"

        primitives.register("delay", delayed)
        result = await primitives.call("delay", "test")
        assert result.ok
        assert result.value == "got test"

    def test_list_available(self):
        primitives = Primitives()
        primitives.register("read", lambda: None)
        primitives.register("write", lambda x: None)
        assert primitives.list_available() == ["read", "write"]


# ── PythonExecutionSession ────────────────────────────────────────────


class TestPythonExecutionSession:
    @pytest.mark.asyncio
    async def test_execute_simple_code(self):
        session = PythonExecutionSession()
        result = await session.execute("result = 1 + 1")
        assert result.ok
        assert result.value == "2"

    @pytest.mark.asyncio
    async def test_execute_code_with_print(self):
        session = PythonExecutionSession()
        result = await session.execute('print("hello world"); result = 42')
        assert result.ok
        assert "hello world" in result.stdout

    @pytest.mark.asyncio
    async def test_execute_code_with_error(self):
        session = PythonExecutionSession()
        result = await session.execute("raise ValueError('test error')")
        assert not result.ok

    @pytest.mark.asyncio
    async def test_execute_empty_code(self):
        session = PythonExecutionSession()
        result = await session.execute("result = None")
        assert result.ok

    @pytest.mark.asyncio
    async def test_timeout_kills_execution(self):
        session = PythonExecutionSession(timeout=0.5)
        result = await session.execute(
            "import time; time.sleep(10); result = 'never'"
        )
        assert not result.ok
        assert "timed out" in result.error.lower()

    @pytest.mark.asyncio
    async def test_last_expression_captured(self):
        session = PythonExecutionSession()
        result = await session.execute("_ = 2 * 3")
        assert result.ok
        assert result.value == "6"


# ── CodeActActor ───────────────────────────────────────────────────────


class TestCodeActActor:
    def test_init_with_defaults(self):
        async def noop_llm(prompt: str) -> str:
            return "result = 'done'"

        actor = CodeActActor(noop_llm)
        assert actor.primitives is not None
        assert actor.config.max_turns == 15

    @pytest.mark.asyncio
    async def test_run_single_turn(self):
        call_count = 0

        async def fake_llm(prompt: str) -> str:
            nonlocal call_count
            call_count += 1
            return "result = {'done': True, 'summary': 'completed'}"

        actor = CodeActActor(fake_llm)
        history = await actor.run("Do a simple task")
        assert len(history) >= 1
        assert history[0].result.ok
        assert call_count >= 1

    @pytest.mark.asyncio
    async def test_run_stops_on_max_turns(self):
        async def fake_llm(prompt: str) -> str:
            return "result = 1"  # never signals done

        config = CodeActConfig(max_turns=3)
        actor = CodeActActor(fake_llm, config=config)
        history = await actor.run("Infinite task")
        assert len(history) <= 3

    @pytest.mark.asyncio
    async def test_run_stops_when_llm_fails(self):
        call_count = 0

        async def flaky_llm(prompt: str) -> str:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return "result = 'first'"
            raise RuntimeError("LLM API error")

        actor = CodeActActor(flaky_llm)
        history = await actor.run("Task")
        assert len(history) == 1  # first succeeds, second fails

    def test_extract_code_strips_markdown_fence(self):
        raw = "```python\nresult = 42\n```"
        code = CodeActActor._extract_code(raw)
        assert code == "result = 42"

    def test_extract_code_strips_generic_fence(self):
        raw = "```\nresult = 'hello'\n```"
        code = CodeActActor._extract_code(raw)
        assert code == "result = 'hello'"

    def test_extract_code_passes_through_plain(self):
        raw = "result = 1 + 1"
        assert CodeActActor._extract_code(raw) == "result = 1 + 1"

    @pytest.mark.asyncio
    async def test_run_with_primitives(self):
        primitives = Primitives()
        primitives.register("get_data", lambda: "sample data")

        async def fake_llm(prompt: str) -> str:
            return "result = {'done': True}"

        actor = CodeActActor(fake_llm, primitives=primitives)
        history = await actor.run("Task")
        assert len(history) >= 1
        assert history[0].result.ok


# ── AsyncExecutionHandle ──────────────────────────────────────────────


class TestAsyncExecutionHandle:
    @pytest.mark.asyncio
    async def test_initial_state_is_idle(self):
        handle = AsyncExecutionHandle(label="test")
        assert handle.state == ExecutionState.IDLE
        assert not handle.is_active

    @pytest.mark.asyncio
    async def test_attach_sets_running(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)
        assert handle.state == ExecutionState.RUNNING
        assert handle.is_active
        await task

    @pytest.mark.asyncio
    async def test_pause_and_resume(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)
        assert handle.state == ExecutionState.RUNNING

        await handle.pause()
        assert handle.state == ExecutionState.PAUSED

        await handle.resume()
        assert handle.state == ExecutionState.RUNNING
        await task

    @pytest.mark.asyncio
    async def test_stop_from_running(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        await handle.stop("user cancelled")
        assert handle.state == ExecutionState.STOPPING
        assert handle.should_stop()
        await task

    @pytest.mark.asyncio
    async def test_interject_adds_message_to_queue(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        await handle.interject("Please reconsider")
        msg = await handle.check_interject()
        assert msg == "Please reconsider"
        await task

    @pytest.mark.asyncio
    async def test_drain_interjections_collects_all(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        await handle.interject("msg1")
        await handle.interject("msg2")
        messages = await handle.drain_interjections()
        assert len(messages) == 2
        assert messages == ["msg1", "msg2"]
        await task

    @pytest.mark.asyncio
    async def test_ask_returns_state_summary(self):
        handle = AsyncExecutionHandle(label="my-task")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        answer = await handle.ask("What is happening?")
        assert "my-task" in answer
        assert "RUNNING" in answer
        await task

    @pytest.mark.asyncio
    async def test_check_pause_blocks_when_paused(self):
        handle = AsyncExecutionHandle(label="test")
        pause_seen = False

        async def worker():
            nonlocal pause_seen
            await handle.check_pause()
            pause_seen = True

        task = asyncio.create_task(worker())
        handle.attach(task)
        await handle.pause()

        # Worker should be blocked at check_pause
        await asyncio.sleep(0.05)
        assert not pause_seen

        await handle.resume()
        await task
        assert pause_seen

    @pytest.mark.asyncio
    async def test_events_are_recorded(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        await handle.pause()
        await handle.resume()
        await handle.interject("hello")
        await handle.stop("done")
        await task

        actions = [e.action for e in handle.events]
        assert "pause" in actions
        assert "resume" in actions
        assert "interject" in actions
        assert "stop" in actions

    @pytest.mark.asyncio
    async def test_mark_completed_sets_state(self):
        handle = AsyncExecutionHandle(label="test")
        handle.mark_completed("result data")
        assert handle.state == ExecutionState.COMPLETED
        assert not handle.is_active

    @pytest.mark.asyncio
    async def test_mark_failed_sets_state(self):
        handle = AsyncExecutionHandle(label="test")
        handle.mark_failed("something broke")
        assert handle.state == ExecutionState.FAILED

    @pytest.mark.asyncio
    async def test_double_pause_is_noop(self):
        handle = AsyncExecutionHandle(label="test")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        handle.attach(task)

        await handle.pause()
        await handle.pause()  # should not raise or change state
        assert handle.state == ExecutionState.PAUSED
        await handle.resume()
        await task


# ── HandleRegistry ─────────────────────────────────────────────────────


class TestHandleRegistry:
    @pytest.mark.asyncio
    async def test_register_and_get(self):
        registry = HandleRegistry()
        handle = AsyncExecutionHandle(label="task-1")
        await registry.register("task-1", handle)
        retrieved = await registry.get("task-1")
        assert retrieved is handle

    @pytest.mark.asyncio
    async def test_get_missing_returns_none(self):
        registry = HandleRegistry()
        assert await registry.get("missing") is None

    @pytest.mark.asyncio
    async def test_unregister_removes(self):
        registry = HandleRegistry()
        handle = AsyncExecutionHandle(label="task-x")
        await registry.register("task-x", handle)
        await registry.unregister("task-x")
        assert await registry.get("task-x") is None

    @pytest.mark.asyncio
    async def test_list_active_reports_states(self):
        registry = HandleRegistry()
        h1 = AsyncExecutionHandle(label="a")

        async def worker():
            pass

        task = asyncio.create_task(worker())
        h1.attach(task)

        h2 = AsyncExecutionHandle(label="b")
        await registry.register("a", h1)
        await registry.register("b", h2)

        states = await registry.list_active()
        assert states["a"] == ExecutionState.RUNNING
        assert states["b"] == ExecutionState.IDLE
        await task


# ── SteeringEvent ──────────────────────────────────────────────────────


def test_steering_event_dataclass():
    event = SteeringEvent(action="pause", message="user request", timestamp="2026-01-01T00:00:00Z")
    assert event.action == "pause"
    assert event.message == "user request"
    assert event.timestamp == "2026-01-01T00:00:00Z"
