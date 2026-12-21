"""Line-delimited JSON-RPC bridge for the stage-1/2 live session."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import json
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from cybercolleague.memory import MemoryConfig, MemoryConsolidator

ChunkWriter = Callable[[dict[str, Any]], None]

_STDOUT_LOCK = threading.Lock()

_READ_ONLY_METHODS = frozenset(
    {
        "ping",
        "runtime_status",
        "intake_status",
        "get_checklist",
        "deep_questions",
        "brain_handoff",
        "project_overview",
        "memory_recall",
        "task_pending",
        "execution_status",
    }
)

_INTAKE_TRACE_METHODS = {
    "voice_capture_start",
    "voice_capture_chunk",
    "voice_capture_transcript",
    "voice_capture_stop",
    "intake_answer_chunk",
    "intake_snapshot",
    "intake_finalize",
    "brain_handoff",
    "execution_reply_record",
}


def _intake_trace_event(
    session_key: str,
    live: Any,
    method: str,
    result: dict[str, Any],
) -> dict[str, Any]:
    """Build a compact audit event explaining one intake round's decisions."""
    segments = [
        str(segment).strip()
        for segment in getattr(live, "_active_intake_segments", [])
        if str(segment).strip()
    ]
    checklist = getattr(live, "checklist", None)
    slots: list[dict[str, str]] = []
    if checklist is not None:
        for slot in getattr(checklist, "slots", []):
            value = str(getattr(slot, "value", "") or "")
            if str(getattr(slot, "key", "")) == "reference" and value:
                value = "[screen/reference captured]"
            slots.append(
                {
                    "key": str(getattr(slot, "key", "")),
                    "status": str(getattr(getattr(slot, "status", ""), "value", "")),
                    "description": str(getattr(slot, "description", ""))[:300],
                    "value": value[:500],
                }
            )
    event_names = {
        "voice_capture_start": "intake_started",
        "voice_capture_chunk": "speech_ingested",
        "voice_capture_transcript": "speech_ingested",
        "voice_capture_stop": "listening_stopped",
        "intake_answer_chunk": "clarification_answer_ingested",
        "intake_snapshot": "readiness_snapshot",
        "intake_finalize": "first_round_decision",
        "brain_handoff": "execution_started",
        "execution_reply_record": "execution_finished",
    }
    event: dict[str, Any] = {
        "event": event_names.get(method, method),
        "method": method,
        "session_key": session_key.strip()[:200] or "default",
        "started_at": str(getattr(live, "_intake_trace_started_at", "")),
        "spoken_segments": segments,
        "inferred_goal": str(getattr(getattr(live, "session", None), "work", None).goal)
        if getattr(getattr(live, "session", None), "work", None) is not None
        else "",
        "checklist_slots": slots,
    }
    heard = result.get("segments")
    if isinstance(heard, list):
        event["new_segments"] = [str(segment) for segment in heard if str(segment).strip()]
    rejected = result.get("rejected_segments")
    if isinstance(rejected, list) and rejected:
        event["rejected_segments"] = rejected
    for key in (
        "reply",
        "checklist_ready",
        "remaining_questions",
        "readiness_confidence",
        "persisted",
    ):
        if key in result:
            event[key] = result[key]
    questions = [
        str(question).strip()
        for question in getattr(live, "_intake_questions", [])
        if str(question).strip()
    ]
    if questions:
        event["blocking_questions"] = questions[:2]
    if method == "intake_finalize":
        event["decision"] = (
            "ask_first_round_question"
            if int(result.get("remaining_questions", 0) or 0) > 0
            else "ready_to_execute"
        )
    return event


class _ProvidedScreenTextExtractor:
    """Return OCR text already extracted by the native desktop app."""

    def __init__(self, text: str = "") -> None:
        self.text = text

    def extract(self, _image_bytes: bytes) -> str:
        return self.text


class BridgeSession:
    """Hold the reusable LiveSession behind the JSON-RPC bridge."""

    def __init__(self, live: Any | None = None) -> None:
        self._lock = threading.RLock()
        self._async_locks: dict[tuple[int, str], asyncio.Lock] = {}
        self._sessions: OrderedDict[str, Any] = OrderedDict()
        self._sessions["default"] = live if live is not None else self._build_live_session()
        self._state_stores: dict[str, Any] = {}
        self._loaded_states: set[tuple[str, str]] = set()

    @property
    def live(self) -> Any:
        with self._lock:
            return self._sessions["default"]

    @live.setter
    def live(self, value: Any) -> None:
        with self._lock:
            self._sessions["default"] = value

    def async_lock_for(self, session_key: str) -> asyncio.Lock:
        """Return a per-session asyncio.Lock bound to the running event loop."""
        key = session_key.strip()[:200] or "default"
        loop_id = id(asyncio.get_running_loop())
        cache_key = (loop_id, key)
        with self._lock:
            lock = self._async_locks.get(cache_key)
            if lock is None:
                lock = asyncio.Lock()
                self._async_locks[cache_key] = lock
            return lock

    def get_live(self, session_key: str = "", *, state_dir: str = "") -> Any:
        key = session_key.strip()[:200] or "default"
        with self._lock:
            live = self._sessions.get(key)
            if live is None:
                live = self._build_live_session()
                self._sessions[key] = live
                while len(self._sessions) > 32:
                    oldest_key, oldest_live = self._sessions.popitem(last=False)
                    if oldest_key == "default":
                        self._sessions[oldest_key] = oldest_live
                        continue
                    stop = getattr(oldest_live, "stop", None)
                    if callable(stop):
                        stop()
            else:
                self._sessions.move_to_end(key)
            store = self._state_store(state_dir)
            if store is not None:
                marker = (str(store.root), key)
                if marker not in self._loaded_states:
                    store.restore(key, live)
                    self._loaded_states.add(marker)
            return live

    def persist_live(self, session_key: str, state_dir: str, live: Any) -> str:
        """Persist bridge state without turning a completed action into a failure."""
        with self._lock:
            store = self._state_store(state_dir)
            if store is None:
                return ""
            key = session_key.strip()[:200] or "default"
            try:
                store.save(key, live)
            except Exception as exc:  # noqa: BLE001 - persistence is best effort.
                return f"CyberColleague state could not be saved: {exc}"
            return ""

    def record_intake_event(
        self,
        session_key: str,
        state_dir: str,
        live: Any,
        method: str,
        result: dict[str, Any],
    ) -> str:
        """Persist an immutable decision trail without affecting the live request."""
        trace_id = str(getattr(live, "_intake_trace_id", "")).strip()
        if not trace_id or method not in _INTAKE_TRACE_METHODS:
            return ""
        with self._lock:
            store = self._state_store(state_dir)
            if store is None:
                return ""
            try:
                store.append_intake_trace(
                    trace_id,
                    _intake_trace_event(session_key, live, method, result),
                )
            except Exception as exc:  # noqa: BLE001 - diagnostics are best effort.
                return f"CyberColleague intake trace could not be saved: {exc}"
            return ""

    def _state_store(self, state_dir: str):
        if not state_dir.strip():
            return None
        from cybercolleague.bridge_state import BridgeStateStore

        root = str(Path(state_dir).expanduser().resolve())
        with self._lock:
            store = self._state_stores.get(root)
            if store is None:
                store = BridgeStateStore(root)
                self._state_stores[root] = store
            return store

    @staticmethod
    def _build_live_session() -> Any:
        from cybercolleague.agent import default_chat_model
        from cybercolleague.workflow import BrainSession, ChecklistEngine, LiveSession

        chat_model = default_chat_model()
        return LiveSession(
            session=BrainSession(),
            chat_model=chat_model,
            checklist_engine=ChecklistEngine(chat_model=chat_model),
            scheduler=None,
            attach_screen=True,
        )

    def reload_runtime_config(self, env_file: str = "") -> dict[str, Any]:
        """Hot-reload .env settings and refresh active session adapters without restarting."""
        from cybercolleague.agent import default_chat_model
        from cybercolleague.config import reload_settings
        from cybercolleague.workflow.sample_handoff import runtime_diagnostics

        reload_settings(env_file or None)
        with self._lock:
            for active_live in self._sessions.values():
                new_model = default_chat_model()
                active_live.chat_model = new_model
                engine = getattr(active_live, "checklist_engine", None)
                if engine is not None:
                    engine.chat_model = new_model
                active_live._desktop_voice_input = None
        return runtime_diagnostics()


def _run_coro_sync(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run a coroutine synchronously whether or not the caller thread has an event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


async def _safe_flush_consolidator(consolidator: MemoryConsolidator) -> None:
    try:
        await consolidator.flush()
    except Exception:  # noqa: BLE001 - background memory extraction is best effort.
        return


def _schedule_background_flush(
    live: Any,
    background_tasks: set[asyncio.Task[Any]],
) -> None:
    consolidator = _memory_consolidator(live)
    task = asyncio.create_task(_safe_flush_consolidator(consolidator))
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def handle_request(
    session: BridgeSession | Any,
    req: dict[str, Any],
    *,
    emit_chunk: ChunkWriter | None = None,
) -> dict[str, Any]:
    """Dispatch one parsed JSON-RPC request and return the final response."""
    request_id = req.get("id")
    method = req.get("method")
    params = req.get("params", {})
    if not isinstance(method, str) or not method:
        return _error(request_id, "missing method")
    if not isinstance(params, dict):
        return _error(request_id, "params must be an object")
    if method == "ping":
        return {"id": request_id, "ok": True, "result": {"pong": True}}
    if method == "reload_runtime_config" and isinstance(session, BridgeSession):
        try:
            reloaded = session.reload_runtime_config(_param_text(params, "env_file"))
        except Exception as exc:  # noqa: BLE001
            return _error(request_id, str(exc) or exc.__class__.__name__)
        return {"id": request_id, "ok": True, "result": reloaded}

    session_key = str(req.get("session_key", ""))
    state_dir = str(req.get("state_dir", ""))
    live = (
        session.get_live(session_key, state_dir=state_dir)
        if isinstance(session, BridgeSession)
        else getattr(session, "live", session)
    )
    try:
        result = _dispatch(live, method, params, request_id=request_id, emit_chunk=emit_chunk)
    except Exception as exc:  # noqa: BLE001 - one bad request must not stop the bridge.
        return _error(request_id, str(exc) or exc.__class__.__name__)
    if isinstance(session, BridgeSession):
        if method not in _READ_ONLY_METHODS:
            warning = session.persist_live(session_key, state_dir, live)
            if warning and isinstance(result, dict):
                result["persistence_warning"] = warning
        trace_warning = session.record_intake_event(
            session_key,
            state_dir,
            live,
            method,
            result,
        )
        if trace_warning and isinstance(result, dict):
            result["trace_warning"] = trace_warning
    return {"id": request_id, "ok": True, "result": result}


async def handle_request_async(
    session: BridgeSession | Any,
    req: dict[str, Any],
    *,
    emit_chunk: ChunkWriter | None = None,
    background_tasks: set[asyncio.Task[Any]] | None = None,
) -> dict[str, Any]:
    """Dispatch one JSON-RPC request without letting slow mutations block reads."""
    request_id = req.get("id")
    method = req.get("method")
    params = req.get("params", {})
    if not isinstance(method, str) or not method:
        return _error(request_id, "missing method")
    if not isinstance(params, dict):
        return _error(request_id, "params must be an object")
    if method == "ping":
        return {"id": request_id, "ok": True, "result": {"pong": True}}
    if method == "reload_runtime_config" and isinstance(session, BridgeSession):
        try:
            reloaded = session.reload_runtime_config(_param_text(params, "env_file"))
        except Exception as exc:  # noqa: BLE001
            return _error(request_id, str(exc) or exc.__class__.__name__)
        return {"id": request_id, "ok": True, "result": reloaded}

    session_key = str(req.get("session_key", ""))
    state_dir = str(req.get("state_dir", ""))

    def _run_read() -> dict[str, Any]:
        live = (
            session.get_live(session_key, state_dir=state_dir)
            if isinstance(session, BridgeSession)
            else getattr(session, "live", session)
        )
        result = _dispatch(live, method, params, request_id=request_id, emit_chunk=emit_chunk)
        if isinstance(session, BridgeSession):
            trace_warning = session.record_intake_event(
                session_key,
                state_dir,
                live,
                method,
                result,
            )
            if trace_warning and isinstance(result, dict):
                result["trace_warning"] = trace_warning
        return result

    if method in _READ_ONLY_METHODS:
        try:
            result = await asyncio.to_thread(_run_read)
        except Exception as exc:  # noqa: BLE001 - one bad request must not stop the bridge.
            return _error(request_id, str(exc) or exc.__class__.__name__)
        return {"id": request_id, "ok": True, "result": result}

    defer_flush = method == "intake_finalize" and background_tasks is not None

    def _run_mutation() -> tuple[Any, dict[str, Any]]:
        live = (
            session.get_live(session_key, state_dir=state_dir)
            if isinstance(session, BridgeSession)
            else getattr(session, "live", session)
        )
        result = _dispatch(
            live,
            method,
            params,
            request_id=request_id,
            emit_chunk=emit_chunk,
            defer_memory_flush=defer_flush,
        )
        if isinstance(session, BridgeSession):
            warning = session.persist_live(session_key, state_dir, live)
            if warning and isinstance(result, dict):
                result["persistence_warning"] = warning
            trace_warning = session.record_intake_event(
                session_key,
                state_dir,
                live,
                method,
                result,
            )
            if trace_warning and isinstance(result, dict):
                result["trace_warning"] = trace_warning
        return live, result

    try:
        if isinstance(session, BridgeSession):
            async with session.async_lock_for(session_key):
                live, result = await asyncio.to_thread(_run_mutation)
        else:
            live, result = await asyncio.to_thread(_run_mutation)
    except Exception as exc:  # noqa: BLE001 - one bad request must not stop the bridge.
        return _error(request_id, str(exc) or exc.__class__.__name__)

    if defer_flush and background_tasks is not None:
        _schedule_background_flush(live, background_tasks)
    return {"id": request_id, "ok": True, "result": result}


def handle_line(
    session: BridgeSession | Any,
    line: str,
    *,
    emit_chunk: ChunkWriter | None = None,
) -> dict[str, Any]:
    """Parse and dispatch one input line, isolating malformed JSON."""
    try:
        req = json.loads(line)
    except json.JSONDecodeError:
        return _error(None, "bad request")
    if not isinstance(req, dict):
        return _error(None, "bad request")
    return handle_request(session, req, emit_chunk=emit_chunk)


async def handle_line_async(
    session: BridgeSession | Any,
    line: str,
    *,
    emit_chunk: ChunkWriter | None = None,
    background_tasks: set[asyncio.Task[Any]] | None = None,
) -> dict[str, Any]:
    """Parse and asynchronously dispatch one input line, isolating malformed JSON."""
    try:
        req = json.loads(line)
    except json.JSONDecodeError:
        return _error(None, "bad request")
    if not isinstance(req, dict):
        return _error(None, "bad request")
    return await handle_request_async(
        session,
        req,
        emit_chunk=emit_chunk,
        background_tasks=background_tasks,
    )


def _configure_utf8_stdio() -> None:
    """Force UTF-8 stdio on Windows pipes where default encoding is cp936/cp1252."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(Exception):
                reconfigure(encoding="utf-8", errors="replace")


async def async_main() -> None:
    """Multiplex line-delimited JSON-RPC requests from stdin without head-of-line blocking."""
    _configure_utf8_stdio()
    bridge = BridgeSession()
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    in_flight: set[asyncio.Task[None]] = set()
    background_tasks: set[asyncio.Task[Any]] = set()

    def _stdin_reader() -> None:
        try:
            for line in sys.stdin:
                loop.call_soon_threadsafe(queue.put_nowait, line)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    reader = threading.Thread(target=_stdin_reader, name="cybercolleague-stdin", daemon=True)
    reader.start()

    async def _process(raw_line: str) -> None:
        response = await handle_line_async(
            bridge,
            raw_line,
            emit_chunk=_write_json,
            background_tasks=background_tasks,
        )
        _write_json(response)

    while True:
        item = await queue.get()
        if item is None:
            break
        task = asyncio.create_task(_process(item))
        in_flight.add(task)
        task.add_done_callback(in_flight.discard)

    if in_flight:
        await asyncio.gather(*list(in_flight), return_exceptions=True)
    if background_tasks:
        await asyncio.gather(*list(background_tasks), return_exceptions=True)


def main() -> None:
    """Entry point for the async multiplexed JSON-RPC bridge."""
    asyncio.run(async_main())


def _dispatch(
    live: Any,
    method: str,
    params: dict[str, Any],
    *,
    request_id: Any,
    emit_chunk: ChunkWriter | None,
    defer_memory_flush: bool = False,
) -> dict[str, Any]:
    if method == "ping":
        return {"pong": True}
    if method == "runtime_status":
        from cybercolleague.workflow.sample_handoff import runtime_diagnostics

        return runtime_diagnostics()
    if method == "reload_runtime_config":
        from cybercolleague.agent import default_chat_model
        from cybercolleague.config import reload_settings
        from cybercolleague.workflow.sample_handoff import runtime_diagnostics

        reload_settings(_param_text(params, "env_file") or None)
        new_model = default_chat_model()
        live.chat_model = new_model
        engine = getattr(live, "checklist_engine", None)
        if engine is not None:
            engine.chat_model = new_model
        live._desktop_voice_input = None
        return runtime_diagnostics()
    if method == "load_sample_task":
        from cybercolleague.workflow.sample_handoff import populate_sample_handoff

        populate_sample_handoff(
            live,
            locale=_param_text(params, "locale") or "zh",
            sample_dir=_param_text(params, "sample_dir"),
        )
        return _project_overview(live)
    if method == "resolve_sample_task":
        from cybercolleague.workflow.sample_handoff import resolve_sample_handoff

        delivery = resolve_sample_handoff(
            live,
            choice=_param_text(params, "choice") or "hybrid",
            locale=_param_text(params, "locale") or "zh",
            output_dir=_param_text(params, "output_dir"),
        )
        overview = _project_overview(live)
        overview["sample_delivery"] = delivery
        return overview
    if method == "voice_capture_start":
        previous_segments = getattr(live, "_active_intake_segments", [])
        if isinstance(previous_segments, list) and any(
            str(segment).strip() for segment in previous_segments
        ):
            # One intake toggle starts one task. A later toggle must not append
            # a new assignment to the previous task's checklist and goal.
            live.reset_task()
        started_at = datetime.now(UTC)
        live._intake_trace_id = f"{started_at.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:12]}"
        live._intake_trace_started_at = started_at.isoformat()
        live.begin_intake_round()
        live._intake_segment_count = 0
        live._active_intake_segments = []
        if _param_text(params, "source") == "renderer":
            live._voice_capture_source = "renderer"
            if _param_text(params, "transcriber") == "doubao":
                return {
                    "started": True,
                    "recording": True,
                    "recorder": "ElectronAudioWorklet",
                    "transcriber": "DoubaoSeeduplex",
                }
            voice_input = _desktop_voice_input(live)
            warm_up = getattr(voice_input.stt, "warm_up", None)
            if callable(warm_up):
                warm_up()
            return {
                "started": True,
                "recording": True,
                "recorder": "SileroVADWeb",
                "transcriber": voice_input.stt.__class__.__name__,
                "audio_level": 0.0,
                "speech_active": False,
                "has_detected_speech": False,
            }
        live._voice_capture_source = "python"
        voice_input = _desktop_voice_input(live)
        started = bool(voice_input.start())
        if not started:
            # A first macOS microphone open can race the TCC permission/device
            # hand-off. Do not cache that failed adapter for the whole session.
            live._desktop_voice_input = None
            voice_input = _desktop_voice_input(live)
            started = bool(voice_input.start())
        return {
            "started": started,
            "recorder": voice_input.recorder.__class__.__name__,
            "transcriber": voice_input.stt.__class__.__name__,
            **_voice_input_status(voice_input),
        }
    if method == "voice_capture_transcript":
        transcript = _required_param_text(params, "text")
        segments, rejected = _queue_voice_segments(
            live,
            [transcript],
            capture_id=_param_text(params, "capture_id"),
            preceding_reply=_param_text(params, "preceding_reply"),
        )
        for segment in segments:
            live.record_intake_answer(segment)
        return {
            "segments": segments,
            "segments_ingested": len(segments),
            **({"rejected_segments": rejected} if rejected else {}),
            **live.intake_status(),
        }
    if method == "voice_capture_reply":
        live.record_intake_reply(_required_param_text(params, "text"))
        return {"recorded": True}
    if method == "voice_capture_chunk":
        renderer_source = _param_text(params, "source") == "renderer"
        if renderer_source:
            # Treat every renderer chunk as a self-describing request. The
            # desktop bridge can be restored or replaced between chunks, so a
            # transient flag set by ``voice_capture_start`` is not a reliable
            # protocol boundary on its own.
            live._voice_capture_source = "renderer"
            if not isinstance(getattr(live, "_active_intake_segments", None), list):
                live._active_intake_segments = []
            if not isinstance(getattr(live, "_intake_segment_count", None), int):
                live._intake_segment_count = 0
        elif getattr(live, "_voice_capture_source", "") != "renderer":
            raise ValueError("renderer voice capture is not active")
        audio_path = _required_param_text(params, "path")
        voice_input = _desktop_voice_input(live)
        transcribe_file = getattr(voice_input, "transcribe_file", None)
        if not callable(transcribe_file):
            raise ValueError("voice transcriber cannot accept desktop audio")
        raw_transcript = str(transcribe_file(audio_path)).strip()
        segments, rejected = _queue_voice_segments(
            live,
            [raw_transcript] if raw_transcript else [],
            capture_id=_param_text(params, "capture_id"),
        )
        return {
            "segments": segments,
            "segments_ingested": len(segments),
            "recording": True,
            "has_detected_speech": bool(segments),
            **({"rejected_segments": rejected} if rejected else {}),
            **live.intake_status(),
        }
    if method in {
        "intake_answer_chunk",
        "execution_answer_chunk",
        "conversation_voice_chunk",
    }:
        audio_path = _required_param_text(params, "path")
        voice_input = _desktop_voice_input(live)
        transcribe_file = getattr(voice_input, "transcribe_file", None)
        if not callable(transcribe_file):
            raise ValueError("voice transcriber cannot accept desktop audio")
        raw_transcript = str(transcribe_file(audio_path)).strip()
        raw_segments = [raw_transcript] if raw_transcript else []
        if method == "intake_answer_chunk":
            segments, rejected = _queue_voice_segments(live, raw_segments)
        else:
            segments, rejected = _filter_voice_segments(raw_segments)
        transcript = " ".join(segments).strip()
        if transcript and method == "intake_answer_chunk":
            live.record_intake_answer(transcript)
        return {
            "transcript": transcript,
            "segments": segments,
            "segments_ingested": len(segments),
            "transcribed": bool(transcript),
            **({"rejected_segments": rejected} if rejected else {}),
            **live.intake_status(),
        }
    if method == "voice_capture_poll":
        voice_input = _desktop_voice_input(live)
        transcribe_ready = getattr(voice_input, "transcribe_ready_segments", None)
        raw_segments = list(transcribe_ready()) if callable(transcribe_ready) else []
        segments, rejected = _queue_voice_segments(live, raw_segments)
        return {
            "segments": segments,
            "segments_ingested": len(segments),
            "pending_intake": live.pending_intake(),
            **({"rejected_segments": rejected} if rejected else {}),
            **_voice_input_status(voice_input),
        }
    if method == "voice_capture_stop":
        if (
            _param_text(params, "source") == "renderer"
            or getattr(live, "_voice_capture_source", "") == "renderer"
        ):
            active_segments = list(getattr(live, "_active_intake_segments", []))
            live._voice_capture_source = ""
            transcript = " ".join(active_segments).strip()
            return {
                "transcript": transcript,
                "segments": [],
                "segments_ingested": 0,
                "transcribed": bool(transcript),
                "pending_intake": live.pending_intake(),
                "recording": False,
                "has_detected_speech": bool(transcript),
            }
        voice_input = _desktop_voice_input(live)
        stop_segmented = getattr(voice_input, "stop_and_transcribe_segments", None)
        if callable(stop_segmented):
            raw_segments = list(stop_segmented())
        else:
            transcript = voice_input.stop_and_transcribe().strip()
            raw_segments = [transcript] if transcript else []
        segments, rejected = _queue_voice_segments(live, raw_segments)
        transcript = " ".join(segments).strip()
        return {
            "transcript": transcript,
            "segments": segments,
            "segments_ingested": len(segments),
            "transcribed": bool(transcript),
            "pending_intake": live.pending_intake(),
            **({"rejected_segments": rejected} if rejected else {}),
        }
    if method == "intake_snapshot":
        active_segments = getattr(live, "_active_intake_segments", [])
        segments = (
            [str(segment).strip() for segment in active_segments if str(segment).strip()]
            if isinstance(active_segments, list)
            else []
        )
        checklist_ready = live._finalize_checklist_from_intake() if segments else False
        return {
            "goal": str(getattr(live.session.work, "goal", "")).strip(),
            "transcript": "\n".join(segments),
            "segments_ingested": len(segments),
            "missing_questions": live.intake_blocking_questions()[:1],
            "checklist_ready": checklist_ready,
            "readiness_confidence": live.intake_readiness_confidence(),
        }
    if method == "intake_status":
        return live.intake_status()
    if method == "intake_finalize":
        # Raw speech is the source of truth. Optional checklist enrichment may
        # finish in the background, but it must never hold the visible reply.
        drained = live.drain_intake(timeout=2.0)
        # Always run the checklist final-pass — fill+discover from the full
        # intake transcript.  This is a separate concern from generating the
        # user-visible reply (which the desktop service does via the managed
        # model).
        checklist_ready = live._finalize_checklist_from_intake()
        # Feed all intake segments to the background memory consolidator.
        # This adapts UnifyAI's MemoryManager chunked-consolidation pattern:
        # accumulated speech is extracted into typed Knowledge/Contact/Task
        # stores that persist across sessions.
        consolidator = _memory_consolidator(live)
        for seg in getattr(live, "_active_intake_segments", []) or []:
            consolidator.feed({"role": "user", "content": str(seg)})
        reply = _param_text(params, "reply").strip()
        if reply:
            live.record_intake_reply(reply)
        else:
            reply = live.finalize_live_intake()
        # Flush durable memory extraction in the background when running under
        # the async bridge so it never blocks the visible intake reply.
        if not defer_memory_flush:
            _run_coro_sync(consolidator.flush())
        remaining = len(live.intake_blocking_questions())
        blocking_questions = live.intake_blocking_questions()[:1]
        active_segments = getattr(live, "_active_intake_segments", [])
        segment_count = len(active_segments) if isinstance(active_segments, list) else 0
        return {
            "reply": reply,
            "drained": drained,
            "pending_intake": live.pending_intake(),
            "segments_ingested": segment_count,
            "persisted": segment_count > 0 and bool(reply),
            "checklist_ready": checklist_ready,
            "remaining_questions": remaining,
            "questions": blocking_questions,
            "readiness_confidence": live.intake_readiness_confidence(),
        }
    if method == "managed_chat_record":
        text = _required_param_text(params, "text")
        reply = _required_param_text(params, "reply")
        live.record_managed_exchange(text, reply)
        return {"reply": reply}
    if method == "execution_reply_record":
        reply = _required_param_text(params, "reply")
        live.record_intake_reply(reply)
        return {"reply": reply}
    if method == "brain_reset":
        _consolidators.pop(_resolve_task_id(live), None)
        live.reset_task()
        return _project_overview(live)
    if method == "start_task":
        checklist = live.start_task(_param_text(params, "goal"))
        return _checklist_result(checklist)
    if method == "brain_start":
        from cybercolleague.workflow import BrainPhase

        requested_goal = _param_text(params, "goal").strip()
        current_goal = str(getattr(live.session.work, "goal", "")).strip()
        if current_goal and requested_goal and current_goal != requested_goal:
            live.reset_task()
        brain = _brain_session(live)
        brain.set_phase(BrainPhase.QUICK_INTAKE)
        checklist = live.start_task_local(requested_goal or brain.work.goal)
        payload = brain.build_brain_handoff()
        payload.update(_checklist_result(checklist))
        return payload
    if method == "ingest":
        checklist = live.ingest(text=_param_text(params, "text"))
        return _checklist_result(checklist)
    if method == "answer_checklist":
        checklist = live.answer_checklist_slot(
            _param_text(params, "slot_key"),
            _param_text(params, "text"),
        )
        return _project_overview(live, checklist=checklist)
    if method == "get_checklist":
        return _checklist_result(getattr(live, "checklist", None))
    if method == "intake_research":
        from cybercolleague.workflow import BrainPhase, coordinate_collaboration

        brain = _brain_session(live)
        brain.set_phase(BrainPhase.DEEP_RESEARCH)
        answer = _param_text(params, "answer")
        # The controller, not the execution model, owns this question gate.
        # A spoken answer resolves one pending question in the same brain.
        if answer:
            coordinate_collaboration(brain, user_message=answer)
            live.record_intake_answer(answer)
        live.study_materials()
        directive = coordinate_collaboration(
            brain,
            checklist_questions=_execution_blocking_questions(live),
            deep_questions=list(live.deep_questions()),
        )
        if directive.get("question"):
            live.record_intake_reply(directive["question"])
        return {
            "ready": directive["action"] in {"plan_task", "execute_step"},
            "question": directive.get("question", ""),
            "question_id": directive.get("question_id", ""),
            "action": directive["action"],
        }
    if method == "ask_missing":
        return {"questions": list(live.ask_missing())}
    if method == "collaboration_tick":
        from cybercolleague.workflow import coordinate_collaboration

        user_message = _param_text(params, "user_message")
        # Fill checklist from history AND the current message (which hasn't
        # been persisted to history yet when the agent calls this tool).
        if hasattr(live, "fill_checklist_from_conversation"):
            live.fill_checklist_from_conversation(current_message=user_message)
        # Feed the user message to the memory consolidator so durable
        # facts, decisions, and commitments are extracted in the background.
        if user_message:
            _memory_consolidator(live).feed({"role": "user", "content": user_message})
        return coordinate_collaboration(
            _brain_session(live),
            checklist_questions=_execution_blocking_questions(live),
            deep_questions=list(live.deep_questions()),
            user_message=user_message,
            action_dimension=_param_text(params, "action_dimension") or "routine_local",
        )
    if method == "chat":
        return {"reply": str(live.on_user_message(_param_text(params, "text")))}
    if method == "stream_chat":
        chunks: list[str] = []
        for chunk in live.stream_user_message(_param_text(params, "text")):
            text = str(chunk)
            chunks.append(text)
            if emit_chunk is not None:
                emit_chunk({"id": request_id, "chunk": text})
        return {"reply": "".join(chunks)}
    if method == "study_materials":
        results = [_deep_read_result(result) for result in live.study_materials()]
        payload = {"results": results}
        payload.update(_checklist_result(getattr(live, "checklist", None)))
        return payload
    if method == "deep_questions":
        return {"questions": list(live.deep_questions())}
    if method == "answer_deep_question":
        live.answer_deep_question(
            _param_text(params, "question"),
            _param_text(params, "text"),
        )
        return _project_overview(live)
    if method == "brain_handoff":
        return _brain_session(live).build_brain_handoff()
    if method == "project_overview":
        return _project_overview(live)
    if method == "brain_phase":
        from cybercolleague.workflow import BrainPhase

        brain = _brain_session(live)
        phase = brain.set_phase(BrainPhase(_param_text(params, "phase")))
        return {"phase": phase.value, "session_id": brain.work.id}
    if method == "brain_memory":
        from cybercolleague.context import ContextImportance, ContextRole, ContextSource
        from cybercolleague.workflow import BrainMemoryLayer, BrainPhase

        phase_text = _param_text(params, "phase")
        item = _brain_session(live).remember(
            _param_text(params, "text"),
            layer=BrainMemoryLayer(_param_text(params, "layer")),
            phase=BrainPhase(phase_text) if phase_text else None,
            title=_param_text(params, "title"),
            role=ContextRole(_param_text(params, "role") or ContextRole.IMPORTANT_NOTE.value),
            source=ContextSource(_param_text(params, "source") or ContextSource.USER_TEXT.value),
            importance=ContextImportance(
                _param_text(params, "importance") or ContextImportance.MEDIUM.value
            ),
            pinned=bool(params.get("pinned", True)),
        )
        return {
            "item": {
                "id": item.id,
                "title": item.title,
                "content": item.content,
                "memory_layer": item.metadata.get("memory_layer", ""),
                "brain_phase": item.metadata.get("brain_phase", ""),
            }
        }
    if method == "plan_update":
        from cybercolleague.context import (
            ContextEventActor,
            ContextEventType,
            ContextImportance,
            ContextRole,
            ContextSource,
        )
        from cybercolleague.workflow import BrainMemoryLayer, TaskStatus

        brain = _brain_session(live)
        steps = _required_string_list(params, "steps", max_items=20)
        brain.work.replace_pending_steps(steps)
        if brain.work.status in {
            TaskStatus.NEW,
            TaskStatus.UNDERSTANDING,
            TaskStatus.NEEDS_CLARIFICATION,
            TaskStatus.DELIVERED,
            TaskStatus.DONE,
        }:
            brain.work.transition(TaskStatus.READY_TO_ACT)
        event = brain.events.record(
            ContextEventType.PLAN_BUILT,
            f"Updated task plan with {len(steps)} steps.",
            actor=ContextEventActor.ASSISTANT,
            importance=ContextImportance.HIGH,
            payload={"steps": steps},
        )
        for item in brain.context.items:
            if item.metadata.get("plan_event_id"):
                item.pinned = False
                item.metadata["superseded"] = True
        memory = brain.remember(
            "\n".join(f"{index}. {step}" for index, step in enumerate(steps, start=1)),
            layer=BrainMemoryLayer.WORKING,
            title="Current task plan",
            role=ContextRole.CURRENT_STATE,
            source=ContextSource.UNKNOWN,
            importance=ContextImportance.HIGH,
            pinned=True,
            metadata={"plan_event_id": event.id},
        )
        return {
            "event": event.to_dict(),
            "memory_item_id": memory.id,
            "task_status": brain.work.status.name,
            "pending_steps": list(brain.work.pending_steps),
            "completed_steps": list(brain.work.completed_steps),
        }
    if method == "observe_context":
        from cybercolleague.context import ContextImportance, ContextRole, ContextSource

        source_text = _param_text(params, "source")
        item = _brain_session(live).record_opened_resource(
            source=ContextSource(source_text) if source_text else ContextSource.UNKNOWN,
            title=_param_text(params, "title"),
            uri_or_path=_param_text(params, "uri_or_path"),
            description=_param_text(params, "content"),
            role=ContextRole(_param_text(params, "role") or ContextRole.REFERENCE.value),
            importance=ContextImportance(
                _param_text(params, "importance") or ContextImportance.MEDIUM.value
            ),
            pinned=bool(params.get("pinned", False)),
            mime_type=_param_text(params, "mime_type"),
        )
        checklist = live.ingest_context_item(item)
        result = {"item": item.to_dict()}
        result.update(_checklist_result(checklist))
        return result
    if method == "capture_screen":
        from cybercolleague.context import CaptureStore, ScreenObserver
        from cybercolleague.workflow import ObservationIngestor

        brain = _brain_session(live)
        configured_root = _param_text(params, "capture_dir")
        capture_base = (
            Path(configured_root).expanduser()
            if configured_root
            else Path.cwd() / ".cybercolleague" / "captures"
        )
        capture_root = capture_base.resolve() / brain.work.id
        observer = ScreenObserver(
            capture_store=CaptureStore(capture_root),
            use_vision=False,
        )
        items = ObservationIngestor(session=brain, observer=observer).ingest_once()
        for item in items:
            live.ingest_context_item(item)
        return {
            "captured": bool(items),
            "items": [item.to_dict() for item in items],
            **_checklist_result(getattr(live, "checklist", None)),
        }
    if method == "ingest_desktop_capture":
        from cybercolleague.context import CaptureStore, ScreenObserver
        from cybercolleague.workflow import ObservationIngestor

        image_path = Path(_required_param_text(params, "path")).expanduser().resolve()
        if not image_path.is_file():
            raise ValueError("desktop capture image does not exist")
        configured_root = _param_text(params, "capture_dir")
        capture_base = (
            Path(configured_root).expanduser()
            if configured_root
            else image_path.parent / "conversation-captures"
        )
        brain = _brain_session(live)
        ocr_text = _param_text(params, "ocr_text").strip()
        capture_root = capture_base.resolve() / brain.work.id
        observer = getattr(live, "_desktop_screen_observer", None)
        if (
            observer is None
            or getattr(getattr(observer, "capture_store", None), "root", None) != capture_root
        ):
            capture_store = CaptureStore(capture_root)
            capture_store.load()
            observer = ScreenObserver(
                capture_store=capture_store,
                capture_fn=image_path.read_bytes,
                text_extractor=_ProvidedScreenTextExtractor(ocr_text),
                use_vision=False,
            )
            live._desktop_screen_observer = observer
        else:
            capture_store = observer.capture_store
            observer.capture_fn = image_path.read_bytes
            observer.text_extractor = _ProvidedScreenTextExtractor(ocr_text)
        items = ObservationIngestor(session=brain, observer=observer).ingest_once()
        for item in items:
            live.ingest_context_item(item)
        live.capture_store = capture_store
        live.attach_screen = True

        semantic_events: list[dict[str, Any]] = []
        if bool(params.get("probe_foreground_window", False)):
            from cybercolleague.context import ContextImportance, ContextRole, ContextSource
            from cybercolleague.context.desktop_observer import DesktopEventType, DesktopObserver

            semantic_observer = getattr(live, "_desktop_semantic_observer", None)
            if semantic_observer is None:
                semantic_observer = DesktopObserver(
                    enable_semantic=True,
                    enable_screen_capture=False,
                )
                live._desktop_semantic_observer = semantic_observer
            events = semantic_observer.poll_window_events()
            semantic_events = [event.to_dict() for event in events]
            if events:
                latest_event = events[-1]
                active_meta = {
                    key: value
                    for key, value in (
                        ("application", latest_event.application),
                        ("window_title", latest_event.window_title),
                        ("file_path", latest_event.file_path),
                        ("page_number", latest_event.page_number),
                    )
                    if value not in (None, "")
                }
                if active_meta:
                    for item in items:
                        item.metadata.update(active_meta)
            for event in events:
                if event.event_type == DesktopEventType.FILE_OPENED and event.file_path:
                    candidate = Path(event.file_path).expanduser()
                    if candidate.is_file():
                        observed_source = (
                            ContextSource.PDF
                            if candidate.suffix.lower() == ".pdf"
                            else ContextSource.FILE
                        )
                        observed_item = brain.record_opened_resource(
                            source=observed_source,
                            title=candidate.name,
                            uri_or_path=str(candidate),
                            description=(
                                f"Observed open in {event.application or 'desktop'} "
                                f"(glanced only; not yet deep-read)."
                            ),
                            role=ContextRole.REFERENCE,
                            importance=ContextImportance.MEDIUM,
                            pinned=False,
                        )
                        live.ingest_context_item(observed_item)

        response: dict[str, Any] = {
            "captured": bool(items),
            "items": [item.to_dict() for item in items],
            "width": int(params.get("width") or 0),
            "height": int(params.get("height") or 0),
            **_checklist_result(getattr(live, "checklist", None)),
        }
        if semantic_events:
            response["semantic_events"] = semantic_events
        return response
    if method in {"execution_update", "automatic_execution_update"}:
        from cybercolleague.context import (
            ContextEventType,
            ContextImportance,
            ContextRole,
            ContextSource,
        )
        from cybercolleague.workflow import BrainMemoryLayer, BrainPhase

        brain = _brain_session(live)
        if method == "automatic_execution_update" and not brain.work.goal.strip():
            return {"recorded": False, "reason": "no_active_goal"}
        if brain.current_phase() != BrainPhase.EXECUTION:
            brain.set_phase(BrainPhase.EXECUTION)
        kind = _required_param_text(params, "kind")
        summary = _required_param_text(params, "summary")
        tool_name = _param_text(params, "tool_name")
        details = _param_text(params, "details")
        evidence = _param_text(params, "evidence")
        correlation_id = _param_text(params, "correlation_id")
        completed_step = _param_text(params, "completed_step")

        tool_kinds = {"tool_started", "tool_succeeded", "tool_failed"}
        if kind in tool_kinds and not tool_name:
            raise ValueError("tool_name is required for tool execution updates")
        if kind == "tool_started":
            event = brain.record_tool_request(
                tool_name,
                summary=summary,
                reason=details,
                input_preview=details,
                correlation_id=correlation_id,
            )
        elif kind in {"tool_succeeded", "tool_failed"}:
            event = brain.record_tool_result(
                tool_name,
                summary=summary,
                success=kind == "tool_succeeded",
                output_preview=details,
                correlation_id=correlation_id,
            )
        elif kind in {"verification_passed", "verification_failed"}:
            event = brain.record_verification(
                summary,
                success=kind == "verification_passed",
                evidence=evidence or details,
                completed_step=completed_step,
            )
        elif kind == "delivered":
            if not _has_successful_verification(brain, ContextEventType):
                raise ValueError(
                    "delivery requires a successful verification after the latest tool action"
                )
            event = brain.record_delivery(summary, result_preview=details)
        else:
            raise ValueError(f"unknown execution update kind: {kind}")

        important = kind in {"tool_failed", "verification_failed", "delivered"}
        memory = brain.remember(
            summary,
            layer=BrainMemoryLayer.EXECUTION,
            phase=BrainPhase.EXECUTION,
            title=f"Execution: {kind}",
            role=ContextRole.CURRENT_STATE,
            source=ContextSource.TERMINAL,
            importance=ContextImportance.HIGH if important else ContextImportance.MEDIUM,
            pinned=kind != "tool_started",
            metadata={
                "execution_kind": kind,
                "execution_event_id": event.id,
                "tool_name": tool_name,
                "correlation_id": correlation_id,
                "evidence": evidence,
                "completed_step": completed_step,
            },
        )
        return {
            "recorded": True,
            "event": event.to_dict(),
            "memory_item_id": memory.id,
            "task_status": brain.work.status.name,
            "pending_steps": list(brain.work.pending_steps),
            "completed_steps": list(brain.work.completed_steps),
        }
    if method == "review_update":
        from cybercolleague.context import ContextImportance, ContextRole, ContextSource
        from cybercolleague.workflow import BrainMemoryLayer, BrainPhase

        brain = _brain_session(live)
        summary = _required_param_text(params, "summary")
        decision = _required_param_text(params, "decision")
        next_step = _param_text(params, "next_step")
        event = brain.record_review(summary, decision=decision, next_step=next_step)
        memory = brain.remember(
            summary,
            layer=BrainMemoryLayer.EXECUTION,
            phase=BrainPhase.EXECUTION,
            title=f"User review: {decision}",
            role=ContextRole.DECISION,
            source=ContextSource.USER_TEXT,
            importance=ContextImportance.HIGH,
            pinned=True,
            metadata={"review_event_id": event.id, "decision": decision},
        )
        return {
            "event": event.to_dict(),
            "memory_item_id": memory.id,
            "task_status": brain.work.status.name,
            "pending_steps": list(brain.work.pending_steps),
            "open_questions": list(brain.work.open_questions),
        }
    # ── Memory consolidation (UnifyAI MemoryManager pattern) ──────
    if method == "memory_feed":
        text = _param_text(params, "text")
        role = params.get("role", "user") if isinstance(params, dict) else "user"
        consolidator = _memory_consolidator(live)
        consolidator.feed({"role": str(role), "content": text})
        return {"fed": True, "buffered": consolidator._message_count}
    if method == "memory_flush":
        consolidator = _memory_consolidator(live)
        counts = _run_coro_sync(consolidator.flush())
        return {"flushed": True, "counts": counts}
    if method == "memory_recall":
        from cybercolleague.memory.stores import recall_all_text

        task_id = getattr(getattr(live, "session", None), "work", None)
        task_id = getattr(task_id, "id", "default") if task_id else "default"
        return {"text": recall_all_text(task_id)}
    # ── Task sync → SchedulerService bridge ──────────────────────
    if method == "task_pending":
        from cybercolleague.memory.stores import TaskStore

        task_id = _resolve_task_id(live)
        store = TaskStore.for_task(task_id)
        tasks = store.list_pending()
        return {
            "tasks": [
                {
                    "task_id": t.task_id,
                    "description": t.description,
                    "schedule": t.schedule,
                    "repeat": t.repeat,
                    "trigger": t.trigger,
                }
                for t in tasks
            ]
        }
    if method == "task_mark_done":
        from cybercolleague.memory.stores import TaskStore

        task_id = _resolve_task_id(live)
        store = TaskStore.for_task(task_id)
        store.mark_done(_param_text(params, "task_id"))
        return {"marked_done": True}
    if method == "task_add":
        from cybercolleague.memory.stores import TaskStore

        task_id = _resolve_task_id(live)
        store = TaskStore.for_task(task_id)
        entry = store.add(
            description=_required_param_text(params, "description"),
            schedule=_param_text(params, "schedule") or "",
            repeat=_param_text(params, "repeat") or "",
            trigger=_param_text(params, "trigger") or "",
        )
        return {"task_id": entry.task_id, "description": entry.description}
    # ── Steering commands (UnifyAI SteerableToolHandle pattern) ──
    if method == "execution_pause":
        from cybercolleague.agent.steering import get_handle_registry

        task_id = _param_text(params, "task_id") or "default"
        registry = get_handle_registry()
        handle = _run_coro_sync(registry.get(task_id))
        if handle and handle.is_active:
            _run_coro_sync(handle.pause())
            return {"paused": True, "task_id": task_id, "state": handle.state.name}
        return {"paused": False, "task_id": task_id, "reason": "no active handle"}
    if method == "execution_resume":
        from cybercolleague.agent.steering import get_handle_registry

        task_id = _param_text(params, "task_id") or "default"
        registry = get_handle_registry()
        handle = _run_coro_sync(registry.get(task_id))
        if handle and handle.state.name == "PAUSED":
            _run_coro_sync(handle.resume())
            return {"resumed": True, "task_id": task_id, "state": handle.state.name}
        return {"resumed": False, "task_id": task_id, "reason": "not paused"}
    if method == "execution_interject":
        from cybercolleague.agent.steering import get_handle_registry

        task_id = _param_text(params, "task_id") or "default"
        message = _param_text(params, "message")
        if not message:
            raise ValueError("message is required for execution_interject")
        registry = get_handle_registry()
        handle = _run_coro_sync(registry.get(task_id))
        if handle and handle.is_active:
            _run_coro_sync(handle.interject(message))
            return {"interjected": True, "task_id": task_id}
        return {"interjected": False, "task_id": task_id, "reason": "no active handle"}
    if method == "execution_stop":
        from cybercolleague.agent.steering import get_handle_registry

        task_id = _param_text(params, "task_id") or "default"
        reason = _param_text(params, "reason") or "user requested stop"
        registry = get_handle_registry()
        handle = _run_coro_sync(registry.get(task_id))
        if handle and handle.is_active:
            _run_coro_sync(handle.stop(reason))
            return {"stopped": True, "task_id": task_id, "reason": reason}
        return {"stopped": False, "task_id": task_id, "reason": "no active handle"}
    if method == "execution_status":
        from cybercolleague.agent.steering import get_handle_registry

        registry = get_handle_registry()
        active = _run_coro_sync(registry.list_active())
        return {"active_handles": {tid: s.name for tid, s in active.items()}}
    raise ValueError(f"unknown method: {method}")


def _desktop_voice_input(live: Any) -> Any:
    """Keep one reusable local recorder/transcriber per desktop session."""
    from cybercolleague.voice import VoiceInput

    voice_input = getattr(live, "_desktop_voice_input", None)
    if voice_input is None:
        voice_input = VoiceInput()
        live._desktop_voice_input = voice_input
    return voice_input


def _voice_input_status(voice_input: Any) -> dict[str, Any]:
    """Read optional live microphone status without breaking older adapters."""
    status_reader = getattr(voice_input, "input_status", None)
    if not callable(status_reader):
        return {}
    status = status_reader()
    return status if isinstance(status, dict) else {}


def _filter_voice_segments(segments: list[str]) -> tuple[list[str], list[dict[str, str]]]:
    """Separate supported speech from ASR noise without losing diagnostics."""
    # Keep this import lazy: the bridge ping/health-check intentionally runs
    # without site-packages before the packaged runtime is fully initialized.
    from cybercolleague.voice import normalize_supported_transcript, transcript_rejection_reason

    accepted: list[str] = []
    rejected: list[dict[str, str]] = []
    for segment in segments:
        raw = str(segment).strip()
        if not raw:
            continue
        normalized = normalize_supported_transcript(raw)
        if normalized:
            accepted.append(normalized)
            continue
        rejected.append({"text": raw, "reason": transcript_rejection_reason(raw)})
    return accepted, rejected


def _queue_voice_segments(
    live: Any,
    segments: list[str],
    *,
    capture_id: str = "",
    preceding_reply: str = "",
) -> tuple[list[str], list[dict[str, str]]]:
    """Persist speech and queue model-backed understanding without a visible reply."""
    cleaned, rejected = _filter_voice_segments(segments)
    if not cleaned:
        return cleaned, rejected
    if live.checklist is None:
        live.start_task_local(live.session.work.goal)
    segment_count = int(getattr(live, "_intake_segment_count", 0))
    for segment in cleaned:
        segment_count += 1
        active_segments = getattr(live, "_active_intake_segments", None)
        if isinstance(active_segments, list):
            active_segments.append(segment)
        live.ingest_live_speech_segment(
            segment,
            sequence=segment_count,
            capture_id=capture_id,
            preceding_reply=preceding_reply,
        )
    live._intake_segment_count = segment_count
    return cleaned, rejected


def _brain_session(live: Any) -> Any:
    from cybercolleague.workflow import as_brain_session

    live.session = as_brain_session(live.session)
    return live.session


def _param_text(params: dict[str, Any], name: str) -> str:
    value = params.get(name, "")
    if value is None:
        return ""
    return str(value)


def _required_param_text(params: dict[str, Any], name: str) -> str:
    value = _param_text(params, name).strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def _required_string_list(
    params: dict[str, Any],
    name: str,
    *,
    max_items: int,
) -> list[str]:
    raw = params.get(name)
    if not isinstance(raw, list):
        raise ValueError(f"{name} must be an array of strings")
    values: list[str] = []
    for item in raw:
        value = str(item).strip()
        if value and value not in values:
            values.append(value[:500])
    if not values:
        raise ValueError(f"{name} must contain at least one non-empty step")
    if len(values) > max_items:
        raise ValueError(f"{name} cannot contain more than {max_items} steps")
    return values


def _has_successful_verification(brain: Any, event_types: Any) -> bool:
    invalidating = {
        event_types.TOOL_REQUESTED,
        event_types.TOOL_RESULT_RECORDED,
        event_types.DELIVERY_RECORDED,
    }
    for event in reversed(brain.events.events):
        if event.event_type == event_types.VERIFICATION_RECORDED:
            return bool(event.payload.get("success"))
        if event.event_type in invalidating:
            return False
    return False


def _checklist_result(checklist: Any | None) -> dict[str, Any]:
    return {
        "checklist": _checklist_dict(checklist),
        "progress": _checklist_progress(checklist),
    }


def _checklist_dict(checklist: Any | None) -> dict[str, Any] | None:
    if checklist is None:
        return None
    return checklist.to_dict()


def _checklist_progress(checklist: Any | None) -> dict[str, int]:
    if checklist is None:
        return {"filled": 0, "total": 0}
    slots = list(getattr(checklist, "slots", []))
    return {"filled": len(checklist.filled()), "total": len(slots)}


# ── Memory consolidator (UnifyAI MemoryManager pattern) ────────────

_consolidators: dict[str, MemoryConsolidator] = {}


def _memory_consolidator(live: Any) -> MemoryConsolidator:
    """Return (or create) the background memory consolidator for the current task.

    Uses the work item's unique ID so two separate tasks with the same wording
    never inherit one another's consolidated memory.
    """
    task_key = _resolve_task_id(live)
    if task_key not in _consolidators:
        _consolidators[task_key] = MemoryConsolidator(
            task_id=task_key,
            config=MemoryConfig(chunk_size=15, knowledge=True, contacts=True, tasks=True),
        )
    return _consolidators[task_key]


def _resolve_task_id(live: Any) -> str:
    """Resolve a stable task ID from the live session."""
    work = getattr(getattr(live, "session", None), "work", None)
    if work is not None:
        tid = getattr(work, "id", "")
        if tid:
            return str(tid)
    goal = getattr(work, "goal", "") if work else ""
    return str(goal).strip()[:80] or "default"


def _project_overview(live: Any, *, checklist: Any | None = None) -> dict[str, Any]:
    """Build one UI-ready view of intake and research without mutating the session."""
    brain = _brain_session(live)
    active_checklist = checklist if checklist is not None else getattr(live, "checklist", None)
    overview = brain.build_brain_handoff()
    overview.update(_checklist_result(active_checklist))
    overview["missing_questions"] = _execution_blocking_questions(live)
    overview["deep_questions"] = list(live.deep_questions())
    overview["conversation"] = [
        {"role": str(message.role), "content": str(message.content)}
        for message in list(getattr(live, "history", []))[-100:]
        if str(getattr(message, "role", "")).strip()
        and str(getattr(message, "content", "")).strip()
    ]

    materials = []
    research_findings = []
    for item in list(brain.context.items):
        source = item.source.value
        is_execution_memory = bool(item.metadata.get("execution_kind"))
        is_material = bool(item.uri_or_path) or source in {
            "code",
            "dataset",
            "document",
            "file",
            "image",
            "obsidian",
            "pdf",
            "presentation",
            "screen",
            "spreadsheet",
            "webpage",
        }
        if is_material and not is_execution_memory:
            read_attempted = bool(item.metadata.get("deep_read_attempted", False))
            read_ok = bool(item.metadata.get("deep_read_ok", item.depth.value == "studied"))
            if item.depth.value == "studied":
                read_status = "studied"
            elif read_attempted and not read_ok:
                read_status = "failed"
            else:
                read_status = "pending"
            materials.append(
                {
                    "id": item.id,
                    "title": item.title or item.uri_or_path or item.id,
                    "source": source,
                    "role": item.role.value,
                    "uri_or_path": item.uri_or_path,
                    "depth": item.depth.value,
                    "pinned": item.pinned,
                    "read_status": read_status,
                    "read_note": str(item.metadata.get("deep_read_note", "")),
                }
            )
        deep_summary = str(item.metadata.get("deep_summary", "")).strip()
        if deep_summary:
            research_findings.append(
                {
                    "item_id": item.id,
                    "title": item.title or item.uri_or_path or item.id,
                    "summary": deep_summary,
                    "source": source,
                    "uri_or_path": item.uri_or_path,
                    "read_ok": bool(
                        item.metadata.get("deep_read_ok", item.depth.value == "studied")
                    ),
                    "read_note": str(item.metadata.get("deep_read_note", "")),
                    "evidence_excerpt": str(item.metadata.get("deep_evidence_excerpt", "")),
                    "analysis_ok": bool(item.metadata.get("deep_analysis_ok", True)),
                }
            )

    known_finding_ids = {finding["item_id"] for finding in research_findings}
    for memory in overview.get("memory_by_layer", {}).get("research", []):
        memory_id = str(memory.get("id", ""))
        if memory_id in known_finding_ids:
            continue
        content = str(memory.get("content", "")).strip()
        if not content:
            continue
        research_findings.append(
            {
                "item_id": memory_id,
                "title": str(memory.get("title", "")) or "Research note",
                "summary": content,
                "source": str(memory.get("source", "")),
                "uri_or_path": "",
                "read_ok": True,
                "read_note": "",
                "evidence_excerpt": "",
                "analysis_ok": True,
            }
        )

    overview["materials"] = materials[-20:]
    overview["research_findings"] = research_findings[-20:]
    return overview


def _execution_blocking_questions(live: Any) -> list[str]:
    """Return the same real blockers to intake UI and execution orchestration."""
    assessed = bool(str(getattr(live, "_intake_assessment_fingerprint", "")).strip())
    if assessed:
        questions = getattr(live, "intake_blocking_questions", None)
        if callable(questions):
            return list(questions())[:2]
    return list(live.ask_missing_local())[:2]


def _deep_read_result(result: Any) -> dict[str, Any]:
    return {
        "item_id": str(getattr(result, "item_id", "")),
        "title": str(getattr(result, "title", "")),
        "summary": str(getattr(result, "summary", "")),
        "questions": list(getattr(result, "questions", [])),
        "read_ok": bool(getattr(result, "read_ok", False)),
        "source": str(getattr(result, "source", "")),
        "uri_or_path": str(getattr(result, "uri_or_path", "")),
        "read_note": str(getattr(result, "read_note", "")),
        "evidence_excerpt": str(getattr(result, "evidence_excerpt", "")),
        "analysis_ok": bool(getattr(result, "analysis_ok", True)),
    }


def _error(request_id: Any, message: str) -> dict[str, Any]:
    return {"id": request_id, "ok": False, "error": message}


def _write_json(message: dict[str, Any]) -> None:
    line = json.dumps(message, ensure_ascii=False) + "\n"
    with _STDOUT_LOCK:
        buffer = getattr(sys.stdout, "buffer", None)
        if buffer is not None:
            buffer.write(line.encode("utf-8", errors="replace"))
            buffer.flush()
        else:
            sys.stdout.write(line)
            sys.stdout.flush()


if __name__ == "__main__":
    main()
