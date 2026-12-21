"""Tests for the line-delimited JSON-RPC bridge."""

from __future__ import annotations

import json

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.bridge import BridgeSession, handle_line, handle_request
from cybercolleague.workflow import ChecklistEngine, LiveSession, WorkflowSession


class FakeChat(ChatModel):
    """Return deterministic JSON/replies without network access."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[ChatMessage], str]] = []

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        self.calls.append((list(messages), system))
        prompt = messages[-1].content
        if 'Return JSON only: {"slots"' in prompt:
            return '{"slots":[{"key":"goal","description":"Goal"},{"key":"deadline","description":"Deadline"}]}'
        if 'Return JSON only: {"filled"' in prompt:
            return (
                '{"filled":[{"key":"deadline","value":"Friday"}],"summary":"Deadline is Friday."}'
            )
        if 'Return JSON only: {"questions"' in prompt:
            return '{"questions":["What is the goal?"]}'
        return "fixed reply"

    def reply_stream(self, messages: list[ChatMessage], *, system: str = ""):
        self.calls.append((list(messages), system))
        yield "fixed "
        yield "stream"


class OfflineChat(ChatModel):
    """Simulate an unavailable model so deterministic fallbacks are exercised."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return ""

    def reply_stream(self, messages: list[ChatMessage], *, system: str = ""):
        return iter(())


def _bridge() -> BridgeSession:
    chat = FakeChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    return BridgeSession(live=live)


def _offline_bridge() -> BridgeSession:
    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    return BridgeSession(live=live)


def test_ping_returns_pong():
    """Test connectivity method."""
    response = handle_request(_bridge(), {"id": 1, "method": "ping", "params": {}})

    assert response == {"id": 1, "ok": True, "result": {"pong": True}}


def test_desktop_voice_capture_starts_and_returns_the_transcript(monkeypatch):
    """The desktop bridge keeps voice capture behind the single intake toggle."""

    class FakeRecorder:
        pass

    class FakeTranscriber:
        pass

    class FakeVoiceInput:
        recorder = FakeRecorder()
        stt = FakeTranscriber()
        ready = ["  第一段项目背景  "]

        def start(self) -> bool:
            return True

        def transcribe_ready_segments(self) -> list[str]:
            segments, self.ready = self.ready, []
            return segments

        def stop_and_transcribe_segments(self) -> list[str]:
            return ["  我想完成数据结构课程项目  "]

    voice_input = FakeVoiceInput()
    monkeypatch.setattr("cybercolleague.bridge._desktop_voice_input", lambda _live: voice_input)
    bridge = _bridge()

    started = handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {}},
    )
    polled = handle_request(
        bridge,
        {"id": 2, "method": "voice_capture_poll", "params": {}},
    )
    stopped = handle_request(
        bridge,
        {"id": 3, "method": "voice_capture_stop", "params": {}},
    )

    assert started["result"] == {
        "started": True,
        "recorder": "FakeRecorder",
        "transcriber": "FakeTranscriber",
    }
    assert polled["result"]["segments"] == ["第一段项目背景"]
    assert polled["result"]["segments_ingested"] == 1
    assert stopped["result"]["transcript"] == "我想完成数据结构课程项目"
    assert stopped["result"]["segments"] == ["我想完成数据结构课程项目"]
    assert stopped["result"]["segments_ingested"] == 1
    assert stopped["result"]["transcribed"] is True

    finalized = handle_request(
        bridge,
        {
            "id": 4,
            "method": "intake_finalize",
            "params": {"reply": "我已经理解项目背景。还需要确认截止时间。"},
        },
    )
    assert finalized["result"]["reply"] == "我已经理解项目背景。还需要确认截止时间。"
    assert bridge.live.history[-1].content == "我已经理解项目背景。还需要确认截止时间。"


def test_renderer_microphone_chunks_bypass_python_device_capture(monkeypatch):
    """The signed Electron app owns macOS microphone access and streams chunks to STT."""

    class FakeRecorder:
        pass

    class FakeTranscriber:
        warmed = False

        def warm_up(self) -> None:
            self.warmed = True

    class FakeVoiceInput:
        recorder = FakeRecorder()
        stt = FakeTranscriber()

        def start(self) -> bool:
            raise AssertionError("Python must not open the microphone for renderer capture")

        def transcribe_file(self, audio_path: str) -> str:
            assert audio_path == "/tmp/desktop-audio.webm"
            return "这里是中文 and this is English"

    voice_input = FakeVoiceInput()
    monkeypatch.setattr("cybercolleague.bridge._desktop_voice_input", lambda _live: voice_input)
    bridge = _bridge()

    started = handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    chunk = handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/desktop-audio.webm", "source": "renderer"},
        },
    )
    stopped = handle_request(
        bridge,
        {"id": 3, "method": "voice_capture_stop", "params": {"source": "renderer"}},
    )

    assert started["result"]["started"] is True
    assert started["result"]["recorder"] == "SileroVADWeb"
    assert voice_input.stt.warmed is True
    assert chunk["result"]["segments"] == ["这里是中文 and this is English"]
    assert chunk["result"]["segments_ingested"] == 1
    assert chunk["result"]["segments_total"] == 1
    assert chunk["result"]["pending_intake"] >= 0
    assert stopped["result"]["transcript"] == "这里是中文 and this is English"
    assert stopped["result"]["transcribed"] is True


def test_renderer_rejects_punctuation_and_unsupported_language_segments(monkeypatch, tmp_path):
    """ASR hallucinations are diagnosed but never counted or fed to the agent."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()
        transcripts = iter(["。", "네, 유정우 졸대야."])

        def transcribe_file(self, _audio_path: str) -> str:
            return next(self.transcripts)

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()
    request_context = {"session_key": "desktop:primary", "state_dir": str(tmp_path)}
    handle_request(
        bridge,
        {
            "id": 1,
            "method": "voice_capture_start",
            "params": {"source": "renderer"},
            **request_context,
        },
    )

    punctuation = handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/punctuation.webm", "source": "renderer"},
            **request_context,
        },
    )["result"]
    korean = handle_request(
        bridge,
        {
            "id": 3,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/korean.webm", "source": "renderer"},
            **request_context,
        },
    )["result"]

    assert punctuation["segments"] == []
    assert punctuation["segments_ingested"] == 0
    assert punctuation["has_detected_speech"] is False
    assert punctuation["rejected_segments"] == [
        {"text": "。", "reason": "punctuation_or_noise_only"}
    ]
    assert korean["segments"] == []
    assert korean["segments_ingested"] == 0
    assert korean["has_detected_speech"] is False
    assert korean["rejected_segments"] == [
        {"text": "네, 유정우 졸대야.", "reason": "unsupported_script"}
    ]
    live = bridge.get_live("desktop:primary", state_dir=str(tmp_path))
    assert live.intake_status()["segments_total"] == 0
    assert getattr(live, "_active_intake_segments", []) == []
    trace_file = next((tmp_path / "intake-runs").glob("*.jsonl"))
    events = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    rejected_events = [event for event in events if event.get("rejected_segments")]
    assert rejected_events[-2]["rejected_segments"][0]["reason"] == ("punctuation_or_noise_only")
    assert rejected_events[-1]["rejected_segments"][0]["reason"] == "unsupported_script"


def test_real_intake_round_writes_spoken_segments_and_decision_trace(monkeypatch, tmp_path):
    """A failed first-round judgment remains inspectable after current state changes."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _offline_bridge()
    request_context = {"session_key": "desktop:primary", "state_dir": str(tmp_path)}

    handle_request(
        bridge,
        {
            "id": 1,
            "method": "voice_capture_start",
            "params": {"source": "renderer"},
            **request_context,
        },
    )
    bridge.get_live("desktop:primary", state_dir=str(tmp_path))._active_intake_segments = [
        "您要请理解我现在说的话。",
        "你现在在我桌面输出一个Word文档。",
        "네, 유정우 졸대야.",
    ]
    finalized = handle_request(
        bridge,
        {"id": 2, "method": "intake_finalize", "params": {}, **request_context},
    )

    assert finalized["result"]["checklist_ready"] is False
    assert finalized["result"]["remaining_questions"] == 1
    trace_files = list((tmp_path / "intake-runs").glob("*.jsonl"))
    assert len(trace_files) == 1
    events = [json.loads(line) for line in trace_files[0].read_text(encoding="utf-8").splitlines()]
    assert events[-1]["event"] == "first_round_decision"
    assert events[-1]["decision"] == "ask_first_round_question"
    assert events[-1]["spoken_segments"][-1] == "네, 유정우 졸대야."
    assert events[-1]["blocking_questions"] == ["这个 Word 文档需要整理或记录哪些内容？"]


def test_spoken_intake_answer_stays_in_the_current_task(monkeypatch):
    """A spoken clarification is transcribed, understood, and shown as a user turn."""

    class FakeVoiceInput:
        def transcribe_file(self, audio_path: str) -> str:
            assert audio_path == "/tmp/intake-answer.wav"
            return "交付一个本地 Demo"

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()

    answered = handle_request(
        bridge,
        {
            "id": 1,
            "method": "intake_answer_chunk",
            "params": {"path": "/tmp/intake-answer.wav"},
        },
    )

    assert answered["result"]["transcript"] == "交付一个本地 Demo"
    assert answered["result"]["segments"] == ["交付一个本地 Demo"]
    assert answered["result"]["segments_ingested"] == 1
    assert answered["result"]["transcribed"] is True
    assert bridge.live.history[-1] == ChatMessage(role="user", content="交付一个本地 Demo")
    assert bridge.live.drain_intake(timeout=2.0)


def test_spoken_execution_answer_is_transcribed_without_reopening_phase_one(monkeypatch):
    """A stage-two answer stays separate from the phase-one intake queue."""

    class FakeVoiceInput:
        def transcribe_file(self, audio_path: str) -> str:
            assert audio_path == "/tmp/execution-answer.wav"
            return "可以使用 AutoDL，预算上限 20 元"

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()

    answered = handle_request(
        bridge,
        {
            "id": 1,
            "method": "execution_answer_chunk",
            "params": {"path": "/tmp/execution-answer.wav"},
        },
    )

    assert answered["result"]["transcript"] == "可以使用 AutoDL，预算上限 20 元"
    assert answered["result"]["transcribed"] is True
    assert bridge.live.history == []
    assert bridge.live.pending_intake() == 0


def test_spoken_conversation_supplement_does_not_reopen_or_mutate_intake(monkeypatch):
    """Composer dictation returns text only; normal chat owns the task update."""

    class FakeVoiceInput:
        def transcribe_file(self, audio_path: str) -> str:
            assert audio_path == "/tmp/conversation-update.wav"
            return "补充一下，文档要给老师看"

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()
    bridge.live._active_intake_segments = ["原始任务"]

    answered = handle_request(
        bridge,
        {
            "id": 1,
            "method": "conversation_voice_chunk",
            "params": {"path": "/tmp/conversation-update.wav"},
        },
    )

    assert answered["result"]["transcript"] == "补充一下，文档要给老师看"
    assert bridge.live._active_intake_segments == ["原始任务"]
    assert bridge.live.history == []
    assert bridge.live.pending_intake() == 0


def test_intake_status_reports_silent_background_understanding(monkeypatch):
    """The desktop can show real per-segment progress without visible replies."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, _audio_path: str) -> str:
            return "先做一个 Python 版本"

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/desktop-audio.wav", "source": "renderer"},
        },
    )
    assert bridge.live.drain_intake(timeout=2.0)

    status = handle_request(bridge, {"id": 3, "method": "intake_status", "params": {}})

    assert status["result"] == {
        "segments_total": 1,
        "segments_processed": 1,
        "segments_understood": 0,
        "segments_degraded": 1,
        "segments_failed": 0,
        "pending_intake": 0,
    }

    handle_request(
        bridge,
        {"id": 4, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    next_round = handle_request(bridge, {"id": 5, "method": "intake_status", "params": {}})
    assert next_round["result"] == {
        "segments_total": 0,
        "segments_processed": 0,
        "segments_understood": 0,
        "segments_degraded": 0,
        "segments_failed": 0,
        "pending_intake": 0,
    }


def test_renderer_audio_requests_recover_after_transient_capture_state_is_lost(monkeypatch):
    """Each desktop chunk and stop request carries enough state to recover safely."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, _audio_path: str) -> str:
            return "我正在讲课程项目 and the expected result"

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _bridge()

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    del bridge.live._voice_capture_source
    del bridge.live._active_intake_segments

    chunk = handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/desktop-audio.webm", "source": "renderer"},
        },
    )
    del bridge.live._voice_capture_source
    stopped = handle_request(
        bridge,
        {"id": 3, "method": "voice_capture_stop", "params": {"source": "renderer"}},
    )

    assert chunk["result"]["segments_ingested"] == 1
    assert stopped["result"]["transcript"] == "我正在讲课程项目 and the expected result"
    assert stopped["result"]["recording"] is False


def test_desktop_voice_capture_rebuilds_a_failed_cold_start(monkeypatch):
    """A transient first microphone adapter is replaced without an app restart."""

    class FakeRecorder:
        pass

    class FakeTranscriber:
        pass

    class FakeVoiceInput:
        recorder = FakeRecorder()
        stt = FakeTranscriber()

        def __init__(self, started: bool) -> None:
            self.started = started

        def start(self) -> bool:
            return self.started

    adapters = iter([FakeVoiceInput(False), FakeVoiceInput(True)])
    monkeypatch.setattr("cybercolleague.bridge._desktop_voice_input", lambda _live: next(adapters))

    started = handle_request(
        _bridge(),
        {"id": 1, "method": "voice_capture_start", "params": {}},
    )

    assert started["result"]["started"] is True


def test_offline_intake_finalizes_from_the_current_speech_without_waiting_for_an_agent(monkeypatch):
    """Stage one always returns a useful local first response, even with no model."""

    class FakeRecorder:
        pass

    class FakeTranscriber:
        pass

    class FakeVoiceInput:
        recorder = FakeRecorder()
        stt = FakeTranscriber()

        def start(self) -> bool:
            return True

        def stop_and_transcribe_segments(self) -> list[str]:
            return ["课程设计需要把实际问题抽象成数据结构", "最后要交代码和演示结果"]

    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )
    bridge = _offline_bridge()

    handle_request(bridge, {"id": 1, "method": "voice_capture_start", "params": {}})
    handle_request(bridge, {"id": 2, "method": "voice_capture_stop", "params": {}})
    finalized = handle_request(
        bridge,
        {"id": 3, "method": "intake_finalize", "params": {}},
    )

    reply = finalized["result"]["reply"]
    assert reply.startswith("我已经理解刚才的信息")
    assert "课程设计需要把实际问题抽象成数据结构" not in reply
    assert "What outcome" not in reply
    assert finalized["result"]["segments_ingested"] == 2
    assert finalized["result"]["pending_intake"] >= 0
    assert finalized["result"]["checklist_ready"] is True
    assert finalized["result"]["remaining_questions"] == 0


def test_new_voice_intake_does_not_reuse_a_previous_task(monkeypatch):
    """Starting intake again creates a clean task instead of mixing assignments."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            pass

    class FakeVoiceInput:
        stt = FakeTranscriber()

    bridge = _offline_bridge()
    bridge.live.session.add_user_goal("旧的论文预实验")
    bridge.live.start_task_local("旧的论文预实验")
    bridge.live._active_intake_segments = ["旧任务说明"]
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )

    started = handle_request(
        bridge,
        {
            "id": 1,
            "method": "voice_capture_start",
            "params": {"source": "renderer"},
        },
    )

    assert started["result"]["started"] is True
    assert bridge.live.session.work.goal == ""
    assert bridge.live.checklist is None
    assert bridge.live._active_intake_segments == []


def test_intake_snapshot_refreshes_goal_from_current_segments_for_model_handoff():
    bridge = _offline_bridge()
    bridge.live.session.add_user_goal("完成课程项目")
    bridge.live._active_intake_segments = ["请先给我一个简单 Demo。", "之后再补完整版本。"]

    snapshot = handle_request(
        bridge,
        {"id": 1, "method": "intake_snapshot", "params": {}},
    )

    assert snapshot["result"]["goal"] == "请先给我一个简单 Demo。之后再补完整版本"
    assert snapshot["result"]["segments_ingested"] == 2
    assert snapshot["result"]["transcript"] == ("请先给我一个简单 Demo。\n之后再补完整版本。")


def test_managed_chat_record_persists_the_real_external_reply():
    bridge = _bridge()

    response = handle_request(
        bridge,
        {
            "id": 1,
            "method": "managed_chat_record",
            "params": {"text": "请读取我正在看的论文", "reply": "我看到了方法图，先确认实验目标。"},
        },
    )

    assert response["result"]["reply"] == "我看到了方法图，先确认实验目标。"
    assert bridge.live.history[-2:] == [
        ChatMessage(role="user", content="请读取我正在看的论文"),
        ChatMessage(role="assistant", content="我看到了方法图，先确认实验目标。"),
    ]


def test_execution_reply_record_persists_only_the_colleague_delivery():
    bridge = _bridge()

    response = handle_request(
        bridge,
        {
            "id": 1,
            "method": "execution_reply_record",
            "params": {"reply": "已经开始搭建课程项目。"},
        },
    )

    assert response["result"]["reply"] == "已经开始搭建课程项目。"
    assert bridge.live.history == [ChatMessage(role="assistant", content="已经开始搭建课程项目。")]


def test_collaboration_tick_routes_the_next_active_step():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Complete parser feature"}},
    )

    response = handle_request(
        bridge,
        {
            "id": 2,
            "method": "collaboration_tick",
            "params": {"user_message": "Please inspect my current work first."},
        },
    )

    assert response["ok"] is True
    assert response["result"]["action"] == "observe_context"
    assert response["result"]["next_tool"] == "capture_screen"
    assert response["result"]["goal"] == "Complete parser feature"


def test_voice_research_gate_waits_for_real_answer_and_keeps_the_same_brain(monkeypatch):
    import cybercolleague.workflow as workflow

    bridge = _offline_bridge()
    handle_request(bridge, {"id": 1, "method": "brain_start", "params": {"goal": "视频任务"}})
    task_id = bridge.live.session.work.id
    study_calls = []
    monkeypatch.setattr(
        LiveSession, "study_materials", lambda self: study_calls.append(self.session.work.id) or []
    )
    messages = []

    def coordinate(session, **kwargs):
        messages.append(kwargs.get("user_message", ""))
        if "使用本地小样本" in messages:
            return {"action": "plan_task"}
        return {
            "action": "wait_for_user",
            "question": "先用本地小样本吗？",
            "question_id": "sample",
        }

    monkeypatch.setattr(workflow, "coordinate_collaboration", coordinate)
    first = handle_request(bridge, {"id": 2, "method": "intake_research"})
    assert first["result"]["ready"] is False
    assert first["result"]["question"] == "先用本地小样本吗？"
    assert bridge.live.session.work.known_facts["brain_phase"] == "deep_research"
    waiting = handle_request(bridge, {"id": 3, "method": "intake_research"})
    assert waiting["result"]["ready"] is False
    answered = handle_request(
        bridge, {"id": 4, "method": "intake_research", "params": {"answer": "使用本地小样本"}}
    )
    assert answered["result"]["ready"] is True
    assert bridge.live.session.work.id == task_id
    assert study_calls == [task_id, task_id, task_id]


def test_voice_research_gate_does_not_claim_failed_material_study_is_ready(monkeypatch):
    import cybercolleague.workflow as workflow

    bridge = _offline_bridge()
    monkeypatch.setattr(LiveSession, "study_materials", lambda self: [])
    monkeypatch.setattr(
        workflow, "coordinate_collaboration", lambda *args, **kwargs: {"action": "study_material"}
    )
    result = handle_request(bridge, {"id": 1, "method": "intake_research"})
    assert result["result"]["ready"] is False


def test_automatic_execution_updates_ignore_sessions_without_an_active_goal():
    response = handle_request(
        _offline_bridge(),
        {
            "id": 1,
            "method": "automatic_execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "Run Edit",
                "tool_name": "Edit",
                "correlation_id": "tool-1",
            },
        },
    )

    assert response["ok"] is True
    assert response["result"] == {"recorded": False, "reason": "no_active_goal"}


def test_collaboration_tick_uses_local_checklist_questions():
    bridge = _bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Complete parser feature"}},
    )
    chat = bridge.live.chat_model
    calls_before_tick = len(chat.calls)

    response = handle_request(
        bridge,
        {"id": 2, "method": "collaboration_tick", "params": {}},
    )

    assert response["ok"] is True
    assert len(chat.calls) == calls_before_tick


def test_collaboration_tick_does_not_revive_optional_questions_after_ready_intake():
    bridge = _offline_bridge()
    bridge.live.session.add_user_goal("完成数据结构课程设计并输出 Word")
    bridge.live.start_task_local("完成数据结构课程设计并输出 Word")
    bridge.live._active_intake_segments = ["请完成数据结构课程设计，最后输出 Word 文档。"]
    bridge.live._finalize_checklist_from_intake()

    response = handle_request(
        bridge,
        {
            "id": 2,
            "method": "collaboration_tick",
            "params": {"user_message": "好的，开始执行。"},
        },
    )

    assert response["ok"] is True
    assert response["result"]["action"] != "ask_user"
    assert response["result"].get("question", "") == ""


def test_start_task_then_get_checklist_returns_checklist():
    """Test task start creates a reusable LiveSession checklist."""
    bridge = _bridge()

    started = handle_request(
        bridge,
        {"id": 1, "method": "start_task", "params": {"goal": "测试任务"}},
    )
    fetched = handle_request(bridge, {"id": 2, "method": "get_checklist", "params": {}})

    assert started["ok"] is True
    assert started["result"]["checklist"]["goal"] == "测试任务"
    assert bridge.live.session.work.goal == "测试任务"
    assert started["result"]["progress"] == {"filled": 1, "total": 1}
    assert fetched["result"]["checklist"] is not None
    assert fetched["result"]["checklist"]["slots"][0]["key"] == "goal"


def test_brain_start_initializes_goal_phase_and_checklist():
    """Test explicit shared brain start returns one coherent phase-1 state."""
    bridge = _bridge()

    response = handle_request(
        bridge,
        {
            "id": 1,
            "method": "brain_start",
            "params": {"goal": "Build the shared brain MVP"},
        },
    )

    assert response["ok"] is True
    result = response["result"]
    assert result["goal"] == "Build the shared brain MVP"
    assert result["current_phase"] == "quick_intake"
    assert result["checklist"]["goal"] == "Build the shared brain MVP"
    assert result["progress"] == {"filled": 1, "total": 1}
    assert result["checklist"]["slots"][0]["value"] == "Build the shared brain MVP"


def test_project_overview_combines_intake_materials_and_research():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Reproduce a paper baseline"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "observe_context",
            "params": {
                "title": "paper.pdf",
                "uri_or_path": "/tmp/paper.pdf",
                "content": "The baseline paper supplied by the user.",
                "source": "pdf",
                "role": "reference",
            },
        },
    )
    item = bridge.live.session.context.items[-1]
    item.mark_studied()
    item.metadata["deep_read_attempted"] = True
    item.metadata["deep_read_ok"] = True
    item.metadata["deep_read_note"] = ""
    item.metadata["deep_evidence_excerpt"] = "The paper reports an accuracy of 91.2%."
    item.metadata["deep_analysis_ok"] = True
    item.metadata["deep_summary"] = "The paper reports an accuracy of 91.2%."
    item.metadata["deep_questions"] = ["Which split produced 91.2%?"]

    response = handle_request(
        bridge,
        {"id": 3, "method": "project_overview", "params": {}},
    )

    assert response["ok"] is True
    overview = response["result"]
    assert overview["goal"] == "Reproduce a paper baseline"
    assert overview["progress"] == {"filled": 2, "total": 2}
    # Dynamic checklist: only goal + expected_output exist, both filled.
    # No missing_questions expected when everything is confirmed.
    assert overview["materials"][0]["title"] == "paper.pdf"
    assert overview["materials"][0]["read_status"] == "studied"
    assert overview["research_findings"][0]["summary"] == (
        "The paper reports an accuracy of 91.2%."
    )
    assert overview["research_findings"][0]["read_ok"] is True
    assert overview["research_findings"][0]["analysis_ok"] is True
    assert overview["research_findings"][0]["evidence_excerpt"].startswith("The paper reports")
    assert overview["deep_questions"] == ["Which split produced 91.2%?"]


def test_project_overview_includes_the_persisted_working_conversation():
    bridge = _bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Reproduce a paper baseline"}},
    )
    handle_request(
        bridge,
        {"id": 2, "method": "chat", "params": {"text": "先确认论文里的评估口径"}},
    )

    overview = handle_request(
        bridge,
        {"id": 3, "method": "project_overview", "params": {}},
    )["result"]

    assert overview["conversation"] == [
        {"role": "user", "content": "先确认论文里的评估口径"},
        {"role": "assistant", "content": "fixed reply"},
    ]


def test_project_overview_does_not_present_execution_events_as_project_materials():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Run the baseline"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "Run the experiment",
                "tool_name": "shell",
            },
        },
    )

    overview = handle_request(
        bridge,
        {"id": 3, "method": "project_overview", "params": {}},
    )["result"]

    assert overview["materials"] == []


def test_project_overview_marks_failed_reads_without_presenting_fallback_as_evidence():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Read a paper"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "observe_context",
            "params": {
                "title": "missing.pdf",
                "uri_or_path": "/tmp/missing.pdf",
                "content": "User-provided fallback description.",
                "source": "pdf",
            },
        },
    )
    item = bridge.live.session.context.items[-1]
    item.metadata.update(
        {
            "deep_read_attempted": True,
            "deep_read_ok": False,
            "deep_read_note": "file not found",
            "deep_evidence_excerpt": "",
            "deep_analysis_ok": False,
            "deep_summary": "Fallback description only.",
        }
    )

    overview = handle_request(
        bridge,
        {"id": 3, "method": "project_overview", "params": {}},
    )["result"]

    assert overview["materials"][0]["read_status"] == "failed"
    finding = overview["research_findings"][0]
    assert finding["read_ok"] is False
    assert finding["analysis_ok"] is False
    assert finding["read_note"] == "file not found"
    assert finding["evidence_excerpt"] == ""


def test_answer_checklist_slot_records_a_precise_user_correction():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Reproduce a paper baseline"}},
    )

    response = handle_request(
        bridge,
        {
            "id": 2,
            "method": "answer_checklist",
            "params": {
                "slot_key": "constraint",
                "text": "Use the paper's public test split and ask before spending money.",
            },
        },
    )

    assert response["ok"] is True
    assert response["result"]["progress"] == {"filled": 2, "total": 2}
    constraint = next(
        slot for slot in response["result"]["checklist"]["slots"] if slot["key"] == "constraint"
    )
    assert constraint["status"] == "confirmed"
    assert "public test split" in constraint["value"]
    assert bridge.live.session.context.items[-1].role.value == "constraint"


def test_answer_deep_question_records_context_and_closes_question():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Reproduce a baseline"}},
    )
    bridge.live._deep_questions = ["Which test split should be used?"]

    response = handle_request(
        bridge,
        {
            "id": 2,
            "method": "answer_deep_question",
            "params": {
                "question": "Which test split should be used?",
                "text": "Use the public split from the paper repository.",
            },
        },
    )

    assert response["ok"] is True
    assert response["result"]["deep_questions"] == []
    assert bridge.live.session.context.items[-1].content == (
        "Use the public split from the paper repository."
    )


def test_brain_start_does_not_wait_for_a_model_generated_checklist():
    bridge = _bridge()
    chat = bridge.live.chat_model

    response = handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Start immediately"}},
    )

    assert response["ok"] is True
    assert chat.calls == []


def test_ingest_returns_updated_checklist_with_progress():
    """Test ingest maps to the existing checklist engine."""
    bridge = _bridge()
    handle_request(bridge, {"id": 1, "method": "start_task", "params": {"goal": "测试任务"}})

    response = handle_request(
        bridge,
        {"id": 2, "method": "ingest", "params": {"text": "Deadline is Friday."}},
    )

    assert response["ok"] is True
    # Offline bridge uses null chat model — ingest delta is empty, only goal remains
    assert response["result"]["progress"] == {"filled": 1, "total": 1}


def test_bad_json_line_returns_error_without_raising():
    """Test malformed input is isolated to one bad-request response."""
    response = handle_line(_bridge(), "{not json")

    assert response == {"id": None, "ok": False, "error": "bad request"}


def test_stream_chat_emits_chunks_and_final_reply():
    """Test streaming chat sends chunk messages before the final response."""
    chunks: list[dict] = []

    response = handle_request(
        _bridge(),
        {"id": "s1", "method": "stream_chat", "params": {"text": "你好"}},
        emit_chunk=chunks.append,
    )

    assert chunks == [{"id": "s1", "chunk": "fixed "}, {"id": "s1", "chunk": "stream"}]
    assert response == {"id": "s1", "ok": True, "result": {"reply": "fixed stream"}}


def test_bridge_exposes_shared_brain_memory():
    """Test JSON-RPC bridge can write and read shared brain memory."""
    bridge = _bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "start_task", "params": {"goal": "Cherry integration"}},
    )
    phase = handle_request(
        bridge,
        {"id": 2, "method": "brain_phase", "params": {"phase": "execution"}},
    )
    memory = handle_request(
        bridge,
        {
            "id": 3,
            "method": "brain_memory",
            "params": {
                "text": "Use shared brain handoff for Cherry execution.",
                "layer": "execution",
                "phase": "execution",
                "title": "Bridge contract",
            },
        },
    )
    handoff = handle_request(bridge, {"id": 4, "method": "brain_handoff", "params": {}})

    assert phase["result"]["phase"] == "execution"
    assert memory["result"]["item"]["title"] == "Bridge contract"
    assert handoff["result"]["current_phase"] == "execution"
    assert handoff["result"]["memory_by_layer"]["execution"][0]["content"] == (
        "Use shared brain handoff for Cherry execution."
    )


def test_bridge_accepts_workspace_long_term_memory_source():
    """Test Cherry workspace recall can cross the JSON bridge without enum drift."""
    response = handle_request(
        _bridge(),
        {
            "id": 1,
            "method": "brain_memory",
            "params": {
                "text": "Remember the established project architecture.",
                "layer": "long_term",
                "phase": "deep_research",
                "source": "workspace-memory",
                "role": "background",
                "importance": "high",
            },
        },
    )

    assert response["ok"] is True
    assert response["result"]["item"]["memory_layer"] == "long_term"
    assert response["result"]["item"]["brain_phase"] == "deep_research"


def test_bridge_records_observed_pdf_with_provenance():
    """Test a shown work artifact becomes traceable shared-brain context."""
    response = handle_request(
        _offline_bridge(),
        {
            "id": 1,
            "method": "observe_context",
            "params": {
                "title": "Experiment results",
                "uri_or_path": "/workspace/results.pdf",
                "content": "The user opened the current research results.",
                "mime_type": "application/pdf",
                "importance": "high",
                "pinned": True,
            },
        },
    )

    assert response["ok"] is True
    item = response["result"]["item"]
    assert item["source"] == "pdf"
    assert item["uri_or_path"] == "/workspace/results.pdf"
    assert item["depth"] == "glanced"
    assert item["pinned"] is True
    reference_slot = next(
        slot for slot in response["result"]["checklist"]["slots"] if slot["key"] == "reference"
    )
    assert reference_slot["status"] == "confirmed"
    assert "/workspace/results.pdf" in reference_slot["value"]


def test_doubao_intake_persists_cloud_transcript_without_local_transcription(monkeypatch):
    def fail_if_called(_live):
        raise AssertionError("Doubao intake must not call the legacy transcriber")

    monkeypatch.setattr("cybercolleague.bridge._desktop_voice_input", fail_if_called)
    bridge = _offline_bridge()
    commands = [
        ("voice_capture_start", {"source": "renderer", "transcriber": "doubao"}),
        ("voice_capture_reply", {"text": "清单的截止日期是什么？"}),
        ("voice_capture_transcript", {"text": "截止日期是本周星期五。"}),
        ("voice_capture_stop", {"source": "renderer"}),
    ]
    for index, (method, params) in enumerate(commands):
        result = handle_request(bridge, {"id": index + 1, "method": method, "params": params})
        assert result["ok"] is True
    assert result["result"]["transcript"] == "截止日期是本周星期五。"
    assert any(
        item.content == "截止日期是本周星期五。" for item in bridge.live.session.context.items
    )
    assert [(turn.role, turn.content) for turn in bridge.live.history][-2:] == [
        ("assistant", "清单的截止日期是什么？"),
        ("user", "截止日期是本周星期五。"),
    ]


def test_bridge_captures_screen_into_shared_context(monkeypatch, tmp_path):
    """Test on-demand screen capture enters the same checklist and brain context."""
    from cybercolleague.context import ContextSource, ObservedSignal

    observer_kwargs = {}

    class FakeScreenObserver:
        def __init__(self, **kwargs) -> None:
            self.kwargs = kwargs
            observer_kwargs.update(kwargs)

        def poll(self):
            return [
                ObservedSignal(
                    source=ContextSource.SCREEN,
                    title="Screen",
                    uri_or_path="/workspace/captures/current.png",
                    snippet="Editor shows the current experiment code.",
                    mime_type="image/png",
                )
            ]

    monkeypatch.setattr("cybercolleague.context.ScreenObserver", FakeScreenObserver)

    capture_dir = tmp_path / ".cybercolleague" / "captures"
    response = handle_request(
        _offline_bridge(),
        {
            "id": 1,
            "method": "capture_screen",
            "params": {"capture_dir": str(capture_dir)},
        },
    )

    assert response["ok"] is True
    assert response["result"]["captured"] is True
    item = response["result"]["items"][0]
    assert item["source"] == "screen"
    assert item["uri_or_path"] == "/workspace/captures/current.png"
    assert item["content"] == "Editor shows the current experiment code."
    assert observer_kwargs["capture_store"].root.parent == capture_dir.resolve()


def test_bridge_attaches_an_electron_desktop_capture_to_the_next_conversation(tmp_path):
    """A desktop test frame becomes real visual context instead of a UI-only status."""
    from PIL import Image

    capture_path = tmp_path / "electron-screen.png"
    Image.new("RGB", (32, 20), color="navy").save(capture_path)
    bridge = _bridge()

    captured = handle_request(
        bridge,
        {
            "id": 1,
            "method": "ingest_desktop_capture",
            "params": {
                "path": str(capture_path),
                "capture_dir": str(tmp_path / "conversation-captures"),
                "width": 32,
                "height": 20,
            },
        },
    )

    assert captured["ok"] is True
    assert captured["result"]["captured"] is True
    assert captured["result"]["items"][0]["source"] == "screen"
    assert bridge.live.attach_screen is True

    response = handle_request(
        bridge,
        {"id": 2, "method": "stream_chat", "params": {"text": "请描述你看到的屏幕。"}},
    )

    assert response["ok"] is True
    chat = bridge.live.chat_model
    assert isinstance(chat, FakeChat)
    messages, _system = chat.calls[-1]
    assert messages[-1].image_bytes is not None
    assert messages[-1].image_bytes.startswith(b"\x89PNG")


def test_bridge_keeps_native_ocr_text_with_the_desktop_capture(tmp_path):
    """Native OCR makes screen text usable even when the execution model has no vision."""
    from PIL import Image

    capture_path = tmp_path / "electron-screen.png"
    Image.new("RGB", (32, 20), color="white").save(capture_path)
    bridge = _bridge()

    captured = handle_request(
        bridge,
        {
            "id": 1,
            "method": "ingest_desktop_capture",
            "params": {
                "path": str(capture_path),
                "capture_dir": str(tmp_path / "conversation-captures"),
                "ocr_text": "置顶：设计 MoE 解码框架；梳理 SSD 实验框架",
            },
        },
    )

    assert captured["ok"] is True
    assert captured["result"]["items"][0]["content"] == (
        "置顶：设计 MoE 解码框架；梳理 SSD 实验框架"
    )


def test_live_voice_segment_is_linked_to_the_screen_visible_when_it_was_spoken(
    monkeypatch,
    tmp_path,
):
    """Speech such as 'look here' keeps the exact contemporaneous desktop frame."""
    from PIL import Image, ImageDraw

    from cybercolleague.context import ContextEventType, ContextSource

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, _audio_path: str) -> str:
            return "看这里，这张图的布局就是我要参考的样式"

    capture_path = tmp_path / "visible-reference.png"
    first_frame = Image.new("RGB", (36, 24), color="white")
    ImageDraw.Draw(first_frame).rectangle((0, 0, 17, 23), fill="black")
    first_frame.save(capture_path)
    bridge = _bridge()
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input", lambda _live: FakeVoiceInput()
    )

    captured = handle_request(
        bridge,
        {
            "id": 1,
            "method": "ingest_desktop_capture",
            "params": {
                "path": str(capture_path),
                "capture_dir": str(tmp_path / "conversation-captures"),
            },
        },
    )
    first_capture_id = captured["result"]["items"][0]["metadata"]["capture_id"]
    second_capture_path = tmp_path / "next-screen.png"
    second_frame = Image.new("RGB", (36, 24), color="white")
    ImageDraw.Draw(second_frame).rectangle((0, 0, 35, 11), fill="black")
    second_frame.save(second_capture_path)
    second_capture = handle_request(
        bridge,
        {
            "id": 2,
            "method": "ingest_desktop_capture",
            "params": {
                "path": str(second_capture_path),
                "capture_dir": str(tmp_path / "conversation-captures"),
            },
        },
    )
    second_capture_id = second_capture["result"]["items"][0]["metadata"]["capture_id"]
    assert first_capture_id != second_capture_id
    handle_request(
        bridge,
        {"id": 3, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    spoken = handle_request(
        bridge,
        {
            "id": 4,
            "method": "voice_capture_chunk",
            "params": {
                "path": "/tmp/desktop-audio.webm",
                "source": "renderer",
                "capture_id": first_capture_id,
            },
        },
    )
    assert bridge.live.drain_intake(timeout=2.0)

    screen_item = next(
        item
        for item in bridge.live.session.context.items
        if item.source == ContextSource.SCREEN and item.metadata["capture_id"] == first_capture_id
    )
    speech_item = next(
        item
        for item in bridge.live.session.context.items
        if item.source == ContextSource.USER_SPEECH and item.title == "Live intake segment 1"
    )
    assert captured["result"]["captured"] is True
    assert spoken["result"]["segments_ingested"] == 1
    assert speech_item.metadata["capture_id"] == first_capture_id
    assert speech_item.metadata["capture_id"] != second_capture_id
    assert speech_item.metadata["screen_context_item_id"] == screen_item.id
    assert speech_item.metadata["screen_attached_to_intake"] is True

    speech_event = bridge.live.session.events.get_by_type(ContextEventType.USER_SAID)[-1]
    assert speech_event.context_item_ids == [speech_item.id, screen_item.id]
    chat = bridge.live.chat_model
    assert isinstance(chat, FakeChat)
    assert any(
        message.image_bytes and message.image_bytes.startswith(b"\x89PNG")
        for messages, _system in chat.calls
        for message in messages
    )


def test_bridge_enforces_execute_verify_deliver_lifecycle():
    """Test execution cannot be delivered until the latest action is verified."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Ship a verified result"}},
    )

    started = handle_request(
        bridge,
        {
            "id": 2,
            "method": "execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "Run the test suite",
                "tool_name": "pytest",
                "correlation_id": "test-1",
            },
        },
    )
    succeeded = handle_request(
        bridge,
        {
            "id": 3,
            "method": "execution_update",
            "params": {
                "kind": "tool_succeeded",
                "summary": "The test suite passed",
                "tool_name": "pytest",
                "details": "344 passed",
                "correlation_id": "test-1",
            },
        },
    )
    premature = handle_request(
        bridge,
        {
            "id": 4,
            "method": "execution_update",
            "params": {"kind": "delivered", "summary": "Delivered before verification"},
        },
    )
    verified = handle_request(
        bridge,
        {
            "id": 5,
            "method": "execution_update",
            "params": {
                "kind": "verification_passed",
                "summary": "Verified the implementation",
                "evidence": "pytest: 344 passed",
            },
        },
    )
    delivered = handle_request(
        bridge,
        {
            "id": 6,
            "method": "execution_update",
            "params": {
                "kind": "delivered",
                "summary": "Delivered the verified implementation",
                "details": "Commit abc123",
            },
        },
    )
    handoff = handle_request(bridge, {"id": 7, "method": "brain_handoff", "params": {}})

    assert started["result"]["task_status"] == "ACTING"
    assert succeeded["result"]["task_status"] == "VERIFYING"
    assert premature["ok"] is False
    assert "requires a successful verification" in premature["error"]
    assert verified["result"]["task_status"] == "READY_TO_ACT"
    assert delivered["result"]["task_status"] == "DELIVERED"
    assert handoff["result"]["task_status"] == "DELIVERED"
    assert "Run the test suite" in handoff["result"]["completed_steps"]
    execution_memory = handoff["result"]["memory_by_layer"]["execution"]
    assert [item["title"] for item in execution_memory][-1] == "Execution: delivered"


def test_bridge_rejects_delivery_while_any_long_task_deliverable_is_still_pending():
    """A verified partial artifact cannot silently close a multi-deliverable task."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "交付代码、测试报告和演示文档"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "plan_update",
            "params": {"steps": ["完成代码", "完成测试报告", "完成演示文档"]},
        },
    )
    handle_request(
        bridge,
        {
            "id": 3,
            "method": "execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "完成代码",
                "tool_name": "code_writer",
                "correlation_id": "code-1",
            },
        },
    )
    handle_request(
        bridge,
        {
            "id": 4,
            "method": "execution_update",
            "params": {
                "kind": "tool_succeeded",
                "summary": "代码已生成",
                "tool_name": "code_writer",
                "correlation_id": "code-1",
            },
        },
    )
    handle_request(
        bridge,
        {
            "id": 5,
            "method": "execution_update",
            "params": {
                "kind": "verification_passed",
                "summary": "代码测试通过",
                "evidence": "pytest: 42 passed",
            },
        },
    )

    premature = handle_request(
        bridge,
        {
            "id": 6,
            "method": "execution_update",
            "params": {
                "kind": "delivered",
                "summary": "代码已完成，宣布整个任务完成",
                "details": "src/",
            },
        },
    )
    handoff = handle_request(bridge, {"id": 7, "method": "brain_handoff", "params": {}})

    assert premature["ok"] is False
    assert "requires every planned step to finish" in premature["error"]
    assert handoff["result"]["task_status"] != "DELIVERED"
    assert handoff["result"]["pending_steps"] == ["完成测试报告", "完成演示文档"]


def test_bridge_tracks_concrete_plan_step_and_user_review():
    """Test execution completes its correlated plan step and feedback reopens work."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "Finish experiment"}},
    )
    planned = handle_request(
        bridge,
        {
            "id": 2,
            "method": "plan_update",
            "params": {"steps": ["Run baseline", "Write report"]},
        },
    )
    handle_request(
        bridge,
        {
            "id": 3,
            "method": "execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "Run baseline",
                "tool_name": "experiment_runner",
                "correlation_id": "baseline-1",
            },
        },
    )
    completed = handle_request(
        bridge,
        {
            "id": 4,
            "method": "execution_update",
            "params": {
                "kind": "tool_succeeded",
                "summary": "Baseline finished",
                "tool_name": "experiment_runner",
                "correlation_id": "baseline-1",
            },
        },
    )
    reviewed = handle_request(
        bridge,
        {
            "id": 5,
            "method": "review_update",
            "params": {
                "summary": "User wants an error analysis section.",
                "decision": "changes_requested",
                "next_step": "Add error analysis",
            },
        },
    )

    assert planned["result"]["pending_steps"] == ["Run baseline", "Write report"]
    assert completed["result"]["completed_steps"] == ["Run baseline"]
    assert completed["result"]["pending_steps"] == ["Write report"]
    assert reviewed["result"]["task_status"] == "READY_TO_ACT"
    assert reviewed["result"]["pending_steps"] == ["Write report", "Add error analysis"]

    replanned = handle_request(
        bridge,
        {
            "id": 6,
            "method": "plan_update",
            "params": {"steps": ["Add error analysis"]},
        },
    )
    plan_items = [
        item for item in bridge.live.session.context.items if item.metadata.get("plan_event_id")
    ]

    assert replanned["result"]["pending_steps"] == ["Add error analysis"]
    assert sum(item.pinned for item in plan_items) == 1
    assert plan_items[0].metadata["superseded"] is True


def test_failed_verification_does_not_complete_plan_step():
    """Test a failed check keeps its associated plan step pending."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {
            "id": 1,
            "method": "plan_update",
            "params": {"steps": ["Verify report"]},
        },
    )
    failed = handle_request(
        bridge,
        {
            "id": 2,
            "method": "execution_update",
            "params": {
                "kind": "verification_failed",
                "summary": "Report check failed",
                "completed_step": "Verify report",
            },
        },
    )

    assert failed["result"]["task_status"] == "NEEDS_REVIEW"
    assert failed["result"]["pending_steps"] == ["Verify report"]
    assert failed["result"]["completed_steps"] == []


def test_bridge_records_failed_tool_for_recovery():
    """Test failed actions remain visible as high-priority execution memory."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {
            "id": 1,
            "method": "execution_update",
            "params": {
                "kind": "tool_started",
                "summary": "Fetch research data",
                "tool_name": "web",
            },
        },
    )
    failed = handle_request(
        bridge,
        {
            "id": 2,
            "method": "execution_update",
            "params": {
                "kind": "tool_failed",
                "summary": "Research data fetch failed",
                "tool_name": "web",
                "details": "Network timeout",
            },
        },
    )
    handoff = handle_request(bridge, {"id": 3, "method": "brain_handoff", "params": {}})

    assert failed["result"]["task_status"] == "NEEDS_REVIEW"
    memory = handoff["result"]["memory_by_layer"]["execution"][-1]
    assert memory["content"] == "Research data fetch failed"
    assert memory["importance"] == "high"


def test_bridge_isolates_shared_brains_by_session_key():
    """Test concurrent Cherry sessions do not leak memory into each other."""
    bridge = BridgeSession()
    for request_id, session_key, text in (
        (1, "agent-a:session-1", "Alpha-only context"),
        (2, "agent-b:session-2", "Beta-only context"),
    ):
        response = handle_request(
            bridge,
            {
                "id": request_id,
                "session_key": session_key,
                "method": "brain_memory",
                "params": {
                    "text": text,
                    "layer": "context",
                    "source": "user_text",
                },
            },
        )
        assert response["ok"] is True

    alpha = handle_request(
        bridge,
        {
            "id": 3,
            "session_key": "agent-a:session-1",
            "method": "brain_handoff",
            "params": {},
        },
    )
    beta = handle_request(
        bridge,
        {
            "id": 4,
            "session_key": "agent-b:session-2",
            "method": "brain_handoff",
            "params": {},
        },
    )

    alpha_context = alpha["result"]["memory_by_layer"]["context"]
    beta_context = beta["result"]["memory_by_layer"]["context"]
    assert [item["content"] for item in alpha_context] == ["Alpha-only context"]
    assert [item["content"] for item in beta_context] == ["Beta-only context"]


def test_brain_start_clears_previous_task_when_goal_changes():
    """Test a new goal in one Cherry session does not inherit the prior task brain."""
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "First task"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "brain_memory",
            "params": {"text": "First-task secret", "layer": "context"},
        },
    )

    restarted = handle_request(
        bridge,
        {"id": 3, "method": "brain_start", "params": {"goal": "Second task"}},
    )
    handoff = handle_request(bridge, {"id": 4, "method": "brain_handoff", "params": {}})

    assert restarted["ok"] is True
    assert restarted["result"]["goal"] == "Second task"
    assert handoff["result"]["memory_by_layer"]["context"] == []
    assert "First-task secret" not in handoff["result"]["agent_context"]


def test_brain_reset_clears_the_previous_task_before_the_user_types_again():
    bridge = _offline_bridge()
    handle_request(
        bridge,
        {"id": 1, "method": "brain_start", "params": {"goal": "First task"}},
    )
    handle_request(
        bridge,
        {"id": 2, "method": "managed_chat_record", "params": {"text": "Context", "reply": "Reply"}},
    )
    bridge.live._active_intake_segments = ["旧语音片段"]
    bridge.live._intake_segment_count = 1
    bridge.live._voice_capture_source = "renderer"

    reset = handle_request(bridge, {"id": 3, "method": "brain_reset", "params": {}})

    assert reset["ok"] is True
    assert reset["result"]["goal"] == ""
    assert reset["result"]["conversation"] == []
    assert bridge.live.session.context.items == []
    assert bridge.live._active_intake_segments == []
    assert bridge.live._intake_segment_count == 0
    assert bridge.live._voice_capture_source == ""


def test_project_overview_is_pure_read_only_and_skips_persistence(tmp_path):
    """Reading overview must never invoke the LLM or write session JSON files."""
    bridge = _bridge()
    live = bridge.live
    live.start_task_local("Read-only check")
    live.record_intake_answer("Here is a user message")
    chat = live.chat_model
    assert isinstance(chat, FakeChat)
    calls_before = len(chat.calls)

    response = handle_request(
        bridge,
        {
            "id": 1,
            "method": "project_overview",
            "params": {},
            "session_key": "default",
            "state_dir": str(tmp_path),
        },
    )

    assert response["ok"] is True
    assert len(chat.calls) == calls_before
    assert list(tmp_path.glob("*.json")) == []


async def test_handle_line_async_does_not_block_reads_or_other_sessions():
    """Slow mutations must not head-of-line block reads or independent sessions."""
    import asyncio
    import time

    from cybercolleague.bridge import handle_line_async

    class SlowChat(ChatModel):
        def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
            time.sleep(0.25)
            return "slow reply"

    slow_live = LiveSession(
        session=WorkflowSession(),
        chat_model=SlowChat(),
        checklist_engine=ChecklistEngine(chat_model=SlowChat()),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=slow_live)
    completion_order: list[str] = []

    async def _run(label: str, payload: dict[str, object]) -> dict[str, object]:
        response = await handle_line_async(bridge, json.dumps(payload))
        completion_order.append(label)
        return response

    slow_task = asyncio.create_task(
        _run(
            "slow_chat",
            {"id": 1, "method": "chat", "params": {"text": "慢速任务"}, "session_key": "default"},
        )
    )
    await asyncio.sleep(0.03)
    fast_results = await asyncio.gather(
        _run("ping", {"id": 2, "method": "ping", "params": {}}),
        _run(
            "intake_status",
            {"id": 3, "method": "intake_status", "params": {}, "session_key": "default"},
        ),
        _run(
            "project_overview",
            {"id": 4, "method": "project_overview", "params": {}, "session_key": "default"},
        ),
        _run(
            "other_session",
            {
                "id": 5,
                "method": "brain_start",
                "params": {"goal": "Independent task"},
                "session_key": "session-b",
            },
        ),
    )
    slow_result = await slow_task

    assert slow_result["ok"] is True
    assert slow_result["result"]["reply"] == "slow reply"
    assert all(result["ok"] is True for result in fast_results)
    assert completion_order[-1] == "slow_chat"
    assert set(completion_order[:-1]) == {
        "ping",
        "intake_status",
        "project_overview",
        "other_session",
    }


def test_runtime_status_and_hot_reload_update_bridge_adapters(tmp_path, monkeypatch):
    env_path = tmp_path / "runtime.env"
    env_path.write_text("LLM_PROVIDER=openai\nASR_PROVIDER=openai\n", encoding="utf-8")
    monkeypatch.setenv("CYBERCOLLEAGUE_ENV_FILE", str(env_path))
    monkeypatch.delenv("LLM_OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ASR_API_KEY", raising=False)
    monkeypatch.delenv("KIMI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    bridge = BridgeSession()
    reloaded_empty = handle_request(
        bridge,
        {"id": 1, "method": "reload_runtime_config", "params": {"env_file": str(env_path)}},
    )
    assert reloaded_empty["ok"] is True
    assert reloaded_empty["result"]["intake_llm"]["configured"] is False
    assert reloaded_empty["result"]["voice_asr"]["configured"] is False

    env_path.write_text(
        "\n".join(
            [
                "LLM_PROVIDER=openai",
                "LLM_OPENAI_API_KEY=gsk_test_dummy_key",
                "LLM_OPENAI_BASE_URL=https://api.groq.com/openai/v1",
                "LLM_OPENAI_MODEL=meta-llama/llama-4-scout-17b-16e-instruct",
                "ASR_PROVIDER=openai",
                "ASR_API_KEY=gsk_test_dummy_key",
                "ASR_BASE_URL=https://api.groq.com/openai/v1",
                "ASR_MODEL=whisper-large-v3",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    reloaded = handle_request(
        bridge,
        {"id": 2, "method": "reload_runtime_config", "params": {"env_file": str(env_path)}},
    )
    status = handle_request(bridge, {"id": 3, "method": "runtime_status", "params": {}})

    assert reloaded["ok"] is True
    assert status["ok"] is True
    assert status["result"]["intake_llm"]["configured"] is True
    assert status["result"]["intake_llm"]["model"] == "meta-llama/llama-4-scout-17b-16e-instruct"
    assert status["result"]["voice_asr"]["configured"] is True
    assert status["result"]["voice_asr"]["model"] == "whisper-large-v3"
    assert "gsk_test_dummy_key" not in json.dumps(status["result"])


def test_sample_handoff_loads_conflict_and_verifies_deliverable(tmp_path):
    bridge = _offline_bridge()
    loaded = handle_request(
        bridge,
        {"id": 1, "method": "load_sample_task", "params": {"locale": "zh"}},
    )
    assert loaded["ok"] is True
    overview = loaded["result"]
    assert overview["current_phase"] == "deep_research"
    assert len(overview["materials"]) == 2
    assert len(overview["research_findings"]) >= 2
    assert len(overview["open_questions"]) == 1

    resolved = handle_request(
        bridge,
        {
            "id": 2,
            "method": "resolve_sample_task",
            "params": {"choice": "hybrid", "locale": "zh", "output_dir": str(tmp_path)},
        },
    )
    assert resolved["ok"] is True
    delivered = resolved["result"]
    assert delivered["current_phase"] == "execution"
    assert delivered["task_status"] == "DELIVERED"
    assert delivered["open_questions"] == []
    report_file = tmp_path / "q4_cost_latency_audit.md"
    assert report_file.is_file()
    assert "118,500" in report_file.read_text(encoding="utf-8")


def test_write_json_emits_utf8_even_when_windows_stdout_defaults_to_gbk(monkeypatch):
    import io
    import sys

    from cybercolleague.bridge import _write_json

    raw_buffer = io.BytesIO()
    gbk_stdout = io.TextIOWrapper(raw_buffer, encoding="gbk", errors="strict")
    monkeypatch.setattr(sys, "stdout", gbk_stdout)

    _write_json({"id": 1, "ok": True, "result": {"text": "• 预算 ≤ ¥120,000 🚀"}})
    decoded = raw_buffer.getvalue().decode("utf-8").strip()
    assert json.loads(decoded)["result"]["text"] == "• 预算 ≤ ¥120,000 🚀"
