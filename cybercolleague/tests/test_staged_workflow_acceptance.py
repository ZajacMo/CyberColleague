"""End-to-end acceptance for spoken intake, deep blockers, and resumption."""

from __future__ import annotations

from cybercolleague.agent import ChatMessage, ChatModel
from cybercolleague.bridge import BridgeSession, handle_request
from cybercolleague.context import ContextSource, ReadResult
from cybercolleague.workflow import ChecklistEngine, DeepReader, LiveSession, WorkflowSession


class OfflineChat(ChatModel):
    """Exercise the deterministic product path without a provider dependency."""

    def reply(self, messages: list[ChatMessage], *, system: str = "") -> str:
        return ""

    def reply_stream(self, messages: list[ChatMessage], *, system: str = ""):
        return iter(())


def test_spoken_phase_one_to_deep_phase_two_to_resumed_plan(monkeypatch) -> None:
    """Simulate the user's complete two-round voice workflow through the bridge."""
    transcripts = {
        "/tmp/intake-1.wav": "我要复现一个本地基线实验。",
        "/tmp/intake-2.wav": "数据使用同一文件夹里的 sample_data.csv。",
        "/tmp/intake-3.wav": "最后输出简体中文 Word 文档到桌面。",
        "/tmp/intake-4.wav": "其他可逆细节你自己决定，不用问我。",
        "/tmp/stage-two-answer.wav": "不允许付费，预算零元，只能使用本地小样本。",
    }

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            return transcripts[audio_path]

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        deep_reader=DeepReader(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    started = handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    assert started["result"]["started"] is True

    for request_id, audio_path in enumerate(list(transcripts)[:4], start=2):
        chunk = handle_request(
            bridge,
            {
                "id": request_id,
                "method": "voice_capture_chunk",
                "params": {"path": audio_path, "source": "renderer"},
            },
        )
        assert chunk["result"]["segments"] == [transcripts[audio_path]]

    handle_request(
        bridge,
        {"id": 6, "method": "voice_capture_stop", "params": {"source": "renderer"}},
    )
    finalized = handle_request(
        bridge,
        {"id": 7, "method": "intake_finalize", "params": {}},
    )

    assert finalized["result"]["checklist_ready"] is True
    assert finalized["result"]["remaining_questions"] == 0
    assert finalized["result"]["readiness_confidence"] >= 0.95
    assert "确认" not in finalized["result"]["reply"]
    assert live.session.work.known_facts["expected_output"]

    live.session.add_reference(
        source=ContextSource.DOCUMENT,
        title="完整实验说明.docx",
        uri_or_path="/tmp/experiment-requirements.docx",
        content="",
    )
    monkeypatch.setattr(
        "cybercolleague.workflow.deep_reading.read_material",
        lambda item, vision_model=None: ReadResult(
            text="完整版本要求在 AutoDL 租 GPU 跑预实验并记录结果。",
            ok=True,
        ),
    )
    studied = handle_request(
        bridge,
        {"id": 8, "method": "study_materials", "params": {}},
    )
    assert len(studied["result"]["results"][0]["questions"]) == 1

    first_stage_two = handle_request(
        bridge,
        {"id": 9, "method": "collaboration_tick", "params": {"user_message": ""}},
    )
    assert first_stage_two["result"]["action"] == "ask_user"
    assert "预算上限" in first_stage_two["result"]["question"]

    spoken_answer = handle_request(
        bridge,
        {
            "id": 10,
            "method": "execution_answer_chunk",
            "params": {"path": "/tmp/stage-two-answer.wav"},
        },
    )
    answer_text = spoken_answer["result"]["transcript"]
    assert "预算零元" in answer_text

    resumed = handle_request(
        bridge,
        {
            "id": 11,
            "method": "collaboration_tick",
            "params": {"user_message": answer_text},
        },
    )
    assert resumed["result"]["answered_question_id"] == first_stage_two["result"]["question_id"]
    assert resumed["result"]["action"] == "plan_task"
    assert resumed["result"]["should_ask_user"] is False

    no_repeat = handle_request(
        bridge,
        {"id": 12, "method": "collaboration_tick", "params": {"user_message": ""}},
    )
    assert no_repeat["result"]["action"] == "plan_task"
    assert no_repeat["result"]["should_ask_user"] is False


def test_first_round_questions_follow_the_actual_spoken_gap(monkeypatch) -> None:
    """One spoken answer fills one gap; the next question changes with the task."""
    transcripts = {
        # Match real bilingual STT punctuation: English greeting ends in an
        # ASCII full stop while the Chinese utterance uses a full-width stop.
        "/tmp/listen.wav": "Hallo. 请听我说话吧。",
        "/tmp/format.wav": "输出一个 Word 文档。",
        "/tmp/content.wav": "记录我从开始信息摄取以来说过的每一句话，保存到桌面。",
    }

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            return transcripts[audio_path]

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/listen.wav", "source": "renderer"},
        },
    )
    first = handle_request(
        bridge,
        {"id": 3, "method": "intake_finalize", "params": {}},
    )["result"]
    assert first["remaining_questions"] == 1
    assert "具体处理哪件事" in first["reply"]
    assert "Demo" not in first["reply"]

    handle_request(
        bridge,
        {
            "id": 4,
            "method": "intake_answer_chunk",
            "params": {"path": "/tmp/format.wav"},
        },
    )
    second = handle_request(
        bridge,
        {"id": 5, "method": "intake_finalize", "params": {}},
    )["result"]
    assert second["remaining_questions"] == 1
    assert "Word 文档需要整理或记录哪些内容" in second["reply"]
    assert "交付的具体结果" not in second["reply"]

    handle_request(
        bridge,
        {
            "id": 6,
            "method": "intake_answer_chunk",
            "params": {"path": "/tmp/content.wav"},
        },
    )
    third = handle_request(
        bridge,
        {"id": 7, "method": "intake_finalize", "params": {}},
    )["result"]
    assert third["remaining_questions"] == 0
    assert third["checklist_ready"] is True
    assert third["readiness_confidence"] >= 0.95
    assert "我现在直接开始" in third["reply"]
    assert live.checklist is not None
    assert live.checklist.goal == (
        "输出一个 Word 文档。记录我从开始信息摄取以来说过的每一句话，保存到桌面"
    )
    assert live.session.work.goal == live.checklist.goal
    goal_slot = next(slot for slot in live.checklist.slots if slot.key == "goal")
    assert goal_slot.value == live.checklist.goal


def test_real_assignment_preamble_cannot_start_an_empty_word_document(monkeypatch) -> None:
    """A format-only voice request must ask for content before execution."""
    transcripts = {
        "/tmp/hearing.wav": "你能听见我说话吧?",
        "/tmp/assignment.wav": "我现在派给你一个任务。",
        "/tmp/word.wav": "派给你一个任务就是输出一个Word文档。结束。",
    }

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            return transcripts[audio_path]

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    for request_id, path in enumerate(transcripts, start=2):
        handle_request(
            bridge,
            {
                "id": request_id,
                "method": "voice_capture_chunk",
                "params": {"path": path, "source": "renderer"},
            },
        )
    finalized = handle_request(
        bridge,
        {"id": 5, "method": "intake_finalize", "params": {}},
    )["result"]

    assert finalized["checklist_ready"] is False
    assert finalized["remaining_questions"] == 1
    assert finalized["readiness_confidence"] == 0.0
    assert "Word 文档需要整理或记录哪些内容" in finalized["reply"]
    assert live.session.work.goal == "输出一个Word文档"


def test_real_task_frame_and_desktop_destination_cannot_start_empty_document(
    monkeypatch,
) -> None:
    """Use the exact latest real-device segments through the full bridge."""
    transcripts = {
        "/tmp/greeting.wav": "你好!",
        "/tmp/task-frame.wav": "我现在给你派一个任务。",
        "/tmp/desktop-word.wav": "这个任务就是你在桌面输出一个Word文档。结束。",
    }

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            return transcripts[audio_path]

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    for request_id, path in enumerate(transcripts, start=2):
        handle_request(
            bridge,
            {
                "id": request_id,
                "method": "voice_capture_chunk",
                "params": {"path": path, "source": "renderer"},
            },
        )
    finalized = handle_request(
        bridge,
        {"id": 5, "method": "intake_finalize", "params": {}},
    )["result"]

    assert finalized["checklist_ready"] is False
    assert finalized["remaining_questions"] == 1
    assert finalized["readiness_confidence"] == 0.0
    assert "Word 文档需要整理或记录哪些内容" in finalized["reply"]
    assert live.session.work.goal == "你在桌面输出一个Word文档"


def test_new_voice_task_asks_about_an_unresolved_prior_reference_even_with_screen(
    monkeypatch,
) -> None:
    """Match the real-device regression through the full bridge boundary."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, _audio_path: str) -> str:
            return "把我刚刚说的那个方案整理成一份文档放在桌面"

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    live.session.add_reference(
        source=ContextSource.SCREEN,
        title="当前屏幕",
        uri_or_path="/tmp/current-screen.jpg",
        content="",
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/prior-reference.wav", "source": "renderer"},
        },
    )
    finalized = handle_request(
        bridge,
        {"id": 3, "method": "intake_finalize", "params": {}},
    )["result"]

    assert finalized["checklist_ready"] is False
    assert finalized["remaining_questions"] == 1
    assert finalized["readiness_confidence"] == 0.0
    assert "那个方案" in finalized["reply"]
    assert "打开对应材料" in finalized["reply"]


def test_spoken_clarification_fills_the_prior_reference_without_repeating_question(
    monkeypatch,
) -> None:
    """The first-round voice answer must close the gap it was asked about."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            if audio_path == "/tmp/task.wav":
                return "把我刚刚说的那个方案整理成一份文档放到桌面"
            return "我说的那个方案就是把我所说的所有内容整理到 Word 文档里面"

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    handle_request(
        bridge,
        {"id": 1, "method": "voice_capture_start", "params": {"source": "renderer"}},
    )
    handle_request(
        bridge,
        {
            "id": 2,
            "method": "voice_capture_chunk",
            "params": {"path": "/tmp/task.wav", "source": "renderer"},
        },
    )
    first = handle_request(
        bridge,
        {"id": 3, "method": "intake_finalize", "params": {}},
    )["result"]
    assert first["remaining_questions"] == 1
    assert "那个方案" in first["reply"]

    answer = handle_request(
        bridge,
        {
            "id": 4,
            "method": "intake_answer_chunk",
            "params": {"path": "/tmp/answer.wav"},
        },
    )["result"]
    assert "所有内容整理到 Word 文档" in answer["transcript"]

    second = handle_request(
        bridge,
        {"id": 5, "method": "intake_finalize", "params": {}},
    )["result"]
    assert second["remaining_questions"] == 0
    assert second["checklist_ready"] is True
    assert "那个方案" not in second["reply"]


def test_twenty_consecutive_voice_tasks_do_not_leak_old_gaps(monkeypatch) -> None:
    """Repeated new tasks alternate ready/blocked without inheriting prior state."""

    class FakeTranscriber:
        def warm_up(self) -> None:
            return None

    class FakeVoiceInput:
        stt = FakeTranscriber()

        def transcribe_file(self, audio_path: str) -> str:
            if "ready" in audio_path:
                return "用 Python 做一个本地排序 Demo，代码保存到桌面，其他细节你决定。"
            return "我想做一个课程项目。"

    chat = OfflineChat()
    live = LiveSession(
        session=WorkflowSession(),
        chat_model=chat,
        checklist_engine=ChecklistEngine(chat_model=chat),
        scheduler=None,
        attach_screen=False,
    )
    bridge = BridgeSession(live=live)
    monkeypatch.setattr(
        "cybercolleague.bridge._desktop_voice_input",
        lambda _live: FakeVoiceInput(),
    )

    for round_number in range(20):
        ready = round_number % 2 == 0
        prefix = round_number * 4
        handle_request(
            bridge,
            {
                "id": prefix + 1,
                "method": "voice_capture_start",
                "params": {"source": "renderer"},
            },
        )
        handle_request(
            bridge,
            {
                "id": prefix + 2,
                "method": "voice_capture_chunk",
                "params": {
                    "path": f"/tmp/{'ready' if ready else 'vague'}-{round_number}.wav",
                    "source": "renderer",
                },
            },
        )
        handle_request(
            bridge,
            {
                "id": prefix + 3,
                "method": "voice_capture_stop",
                "params": {"source": "renderer"},
            },
        )
        finalized = handle_request(
            bridge,
            {"id": prefix + 4, "method": "intake_finalize", "params": {}},
        )["result"]

        assert finalized["checklist_ready"] is ready
        assert finalized["remaining_questions"] == (0 if ready else 1)
        if ready:
            assert finalized["readiness_confidence"] >= 0.95
            assert "具体结果" not in finalized["reply"]
        else:
            assert "课程项目要解决什么问题" in finalized["reply"]
