"""CLI entry point for CyberColleague."""

from __future__ import annotations

import argparse
import asyncio
import sys

try:
    from structlog import get_logger
except ModuleNotFoundError:
    import logging

    get_logger = logging.getLogger

logger = get_logger(__name__)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="CyberColleague - AI Meeting Assistant"
    )
    parser.add_argument(
        "--log-level", default="INFO", help="Log level"
    )
    parser.add_argument(
        "--version", action="store_true", help="Show version"
    )

    subparsers = parser.add_subparsers(dest="command")

    # Server command
    server_parser = subparsers.add_parser("server", help="Start web server")
    server_parser.add_argument("--host", default="0.0.0.0", help="Server host")
    server_parser.add_argument("--port", type=int, default=8000, help="Server port")

    # Meeting command
    meeting_parser = subparsers.add_parser("meeting", help="Meeting operations")
    meeting_parser.add_argument("action", choices=["join", "leave", "list"])
    meeting_parser.add_argument("--url", help="Meeting URL")
    meeting_parser.add_argument("--platform", default="zoom", help="Meeting platform")
    meeting_parser.add_argument("--id", help="Meeting ID")

    # Workflow command
    from cybercolleague.workflow.cli import add_workflow_parser

    add_workflow_parser(subparsers)

    # Live command
    live_parser = subparsers.add_parser("live", help="Start live watch-and-chat loop")
    live_parser.add_argument(
        "--no-screen",
        action="store_true",
        help="Disable background screen observation",
    )
    live_parser.add_argument(
        "--style",
        default="defer",
        choices=["defer", "balanced", "interrupt"],
        help="Clarification style for stage-2 reading",
    )
    voice_reply_group = live_parser.add_mutually_exclusive_group()
    voice_reply_group.add_argument(
        "--voice-reply",
        dest="voice_reply",
        action="store_true",
        default=True,
        help="Read assistant replies aloud",
    )
    voice_reply_group.add_argument(
        "--no-voice-reply",
        dest="voice_reply",
        action="store_false",
        help="Keep assistant replies text-only",
    )

    args = parser.parse_args()

    if args.version:
        from cybercolleague import __version__
        print(f"CyberColleague {__version__}")
        return

    # Configure logging lazily so lightweight commands do not require server deps.
    try:
        from cybercolleague.logging_config import configure_logging

        configure_logging(args.log_level)
    except ModuleNotFoundError:
        pass

    if args.command == "server" or args.command is None:
        import uvicorn

        from cybercolleague.ui.main import app

        logger.info(f"Starting CyberColleague server host={args.host} port={args.port}")
        uvicorn.run(app, host=args.host, port=args.port)

    elif args.command == "meeting":
        asyncio.run(handle_meeting_command(args))

    elif args.command == "workflow":
        from cybercolleague.workflow.cli import handle_workflow_command

        handle_workflow_command(args)

    elif args.command == "live":
        handle_live_command(args)

    else:
        parser.print_help()


async def handle_meeting_command(args):
    """Handle meeting subcommands."""
    if args.action == "join":
        if not args.url:
            print("Error: --url required")
            sys.exit(1)
        print(f"Joining {args.platform} meeting: {args.url}")
        # TODO: Implement actual join

    elif args.action == "leave":
        if not args.id:
            print("Error: --id required")
            sys.exit(1)
        print(f"Leaving meeting: {args.id}")
        # TODO: Implement actual leave

    elif args.action == "list":
        print("Active meetings:")
        # TODO: List from API


def handle_live_command(args: argparse.Namespace) -> None:
    """Run the stage-1 live watch-and-chat REPL."""
    from cybercolleague.capabilities import detect_capabilities
    from cybercolleague.workflow import ClarificationStyle, LiveSession

    caps = detect_capabilities()
    style = ClarificationStyle(args.style)
    voice_reply = bool(getattr(args, "voice_reply", True)) and caps.can_voice_reply
    session = _build_live_workflow_session()

    capture_store = None
    scheduler = None
    if caps.can_see_screen and not args.no_screen:
        from pathlib import Path

        from cybercolleague.context import CaptureStore

        # One shared store: the observer writes frames into it, and LiveSession
        # reads the latest frame back to attach to the chat request.
        capture_store = CaptureStore(Path("data/captures"))
        scheduler = _build_live_scheduler(session, capture_store)

    live = LiveSession(
        session=session,
        scheduler=scheduler,
        capture_store=capture_store,
    )

    # In task mode, observed screen frames are fed into the rolling checklist
    # too. task_state[0] tracks whether we are currently collecting a task; the
    # scheduler callback (set below) reads it.
    task_state = [False]
    if scheduler is not None:
        scheduler.on_new_material = _make_screen_ingest_callback(live, task_state)
    voice_input = None
    if caps.can_voice_input:
        from cybercolleague.voice import VoiceInput

        voice_input = VoiceInput()
    player = None
    if voice_reply:
        from cybercolleague.voice import SpeechPlayer, default_tts

        player = SpeechPlayer(default_tts())
    print(_live_start_message(caps, voice_reply=voice_reply, screen_enabled=scheduler is not None))
    live.start()
    recording = False
    qa_pending: list[str] = []  # remaining one-at-a-time follow-up questions
    deep_question_by_key: dict[str, str] = {}
    try:
        for line in sys.stdin:
            text = line.strip()

            # While recording, the next line (any line, including empty) stops
            # it. Using the single main stdin loop avoids the nested input()
            # call that previously fought this loop for the same stdin.
            if recording:
                recording = False
                print("⏳ 识别中…（首次会下载语音模型，请稍候）")
                speech_text = voice_input.stop_and_transcribe()
                live.start()
                if speech_text:
                    if task_state[0]:
                        live.ingest_async(text=speech_text)
                        print(
                            f"📝 已收到你说的：{speech_text[:30]}…"
                            f"（后台整理中，待处理 {live.pending_intake()} 段）"
                        )
                    else:
                        print(f"你（语音）: {speech_text}")
                        _respond(live, speech_text, player)
                else:
                    print("没听清，再说一次")
                continue

            if not text:
                continue
            if text == "/quit":
                break
            # Q&A mode: a line is the user's answer to the question just asked.
            # Record it (it may also fill other slots), then ask the next one.
            if qa_pending and not text.startswith("/"):
                current_key = qa_pending[0]
                current_deep_question = deep_question_by_key.get(current_key)
                live.ingest(text=text)
                if current_deep_question is not None:
                    live.mark_deep_question_answered(current_deep_question)
                    deep_question_by_key.pop(current_key, None)
                # Always advance past the question we just asked, even if the
                # answer did not fill its slot, so the same item is not asked in a
                # loop. Slot keys that the answer happened to fill are dropped;
                # deep questions are virtual keys and are asked only once.
                qa_pending.pop(0)
                still_empty = (
                    {slot.key for slot in live.checklist.missing()}
                    if live.checklist is not None
                    else set()
                )
                qa_pending[:] = [
                    key
                    for key in qa_pending
                    if key.startswith(_DEEP_QUESTION_PREFIX) or key in still_empty
                ]
                if qa_pending:
                    _ask_next_question(live, qa_pending, player, deep_question_by_key)
                else:
                    print("好，我问的都过了一遍，可以开始推进了。")
                    print(_checklist_progress(live, done=True))
                continue
            if text.startswith("/task"):
                goal = text[len("/task"):].strip()
                if not goal:
                    print("用法: /task <你的任务目标>")
                    continue
                live.start_task(goal)
                slot_count = len(live.checklist.slots) if live.checklist else 0
                task_state[0] = True
                print(
                    f"已开始任务，正在整理需要哪些信息… 共 {slot_count} 个待收集项。"
                    "\n（任务模式：边讲我边整理，/checklist 看进度，/done 让我问你还缺什么）"
                )
                continue
            if text == "/done":
                if not task_state[0] and live.checklist is None:
                    print("还没有任务，用 /task <目标> 开始。")
                    continue
                pending = live.pending_intake()
                if pending > 0:
                    print(f"⏳ 还在消化 {pending} 段，请稍候…")
                    live.drain_intake(on_progress=lambda d, t: print(f"  已消化 {d}/{t}"))
                task_state[0] = False
                qa_pending[:], deep_question_by_key = _build_qa_queue(live)
                if not qa_pending:
                    print("信息差不多齐了，我可以开始推进了。")
                    print(_checklist_progress(live, done=True))
                    continue
                # Ask one at a time, by slot key, so the same slot is never
                # re-asked with reworded text. Each subsequent line is the
                # user's answer; we record it then move to the next empty slot.
                print("我已经听完，有几点想问你（一次一个，你答完我再问下一个）：")
                _ask_next_question(live, qa_pending, player, deep_question_by_key)
                continue
            if text == "/checklist":
                if live.checklist is None:
                    print("还没有任务，用 /task <目标> 开始。")
                    continue
                for slot in live.checklist.slots:
                    if slot.status.value == "filled":
                        print(f"  [✓] {slot.key}: {slot.value[:40]}")
                    else:
                        print(f"  [✗] {slot.key}: {slot.description[:40]}")
                continue
            if text == "/read":
                questions = live.enter_reading(style=style)
                if questions:
                    for question in questions:
                        print(f"助手: {question}")
                else:
                    print("助手: 我暂时没有要追问的问题。")
                continue
            if text == "/study":
                results = live.study_materials()
                if not results:
                    print("没有需要精读的材料")
                    continue
                for result in results:
                    print(f"📖 已精读 {result.title}")
                    summary = result.summary.replace("\n", " ").strip()
                    if summary:
                        print(f"总结: {summary[:80]}")
                print(_checklist_progress(live))
                if live.deep_questions():
                    print("精读后我还有几点想确认，输入 /done 我逐个问你。")
                continue
            if text.startswith("/voice"):
                if not caps.can_voice_reply:
                    print("TTS 未启用：请安装 edge-tts 后再使用语音朗读。")
                    continue
                parts = text.split()
                if len(parts) == 2 and parts[1] in {"on", "off"}:
                    voice_reply = parts[1] == "on"
                    if voice_reply and player is None:
                        from cybercolleague.voice import SpeechPlayer, default_tts

                        player = SpeechPlayer(default_tts())
                    if not voice_reply and player is not None:
                        player.shutdown()
                        player = None
                    print(f"助手朗读已{'开启' if voice_reply else '关闭'}。")
                else:
                    print("用法: /voice on 或 /voice off")
                continue
            if text == "/say":
                if not caps.can_voice_input or voice_input is None:
                    print("语音未启用：请在 .env 配置 ASR（asr_provider + key）")
                    continue
                if not voice_input.start():
                    print("麦克风不可用，请直接打字")
                    continue
                # Pause background screen observation while recording so its
                # output does not interleave with the prompt.
                if live.scheduler is not None:
                    live.scheduler.stop()
                recording = True
                print("🎤 录音中… 再按一次回车停止")
                continue
            if task_state[0]:
                live.ingest_async(text=text)
                print(f"📝 已收到（后台整理中，待处理 {live.pending_intake()} 段）")
                continue
            _respond(live, text, player)
    finally:
        if player is not None:
            player.shutdown()
        live.stop()


def _live_start_message(caps, *, voice_reply: bool, screen_enabled: bool) -> str:
    """Build the live REPL start message."""
    abilities = ["打字"]
    if caps.can_voice_input:
        abilities.append("/say语音")
    if caps.can_voice_reply:
        abilities.append("/voice朗读" if voice_reply else "/voice朗读(关闭)")
    if caps.can_see_screen:
        abilities.append("看屏" if screen_enabled else "看屏(关闭)")

    hints = []
    if not caps.can_voice_input:
        hints.append("语音需在 .env 配置 ASR（asr_provider + key）")
    if not caps.can_voice_reply:
        hints.append("朗读需安装 edge-tts")
    if not caps.can_see_screen:
        hints.append("看屏需配置 LLM key")
    hint_text = f"（{'; '.join(hints)}）" if hints else ""
    task_help = (
        "\n任务模式: /task <目标> 开始，边讲我边整理你还缺哪些信息，"
        "/checklist 看进度，/done 让我一次性问你，/study 精读已看过的材料。"
    )
    return f"Live session. 可用: {' '.join(abilities)}。{hint_text}{task_help}"


def _checklist_progress(live, *, done: bool = False) -> str:
    """Describe how much of the task checklist is filled."""
    checklist = getattr(live, "checklist", None)
    if checklist is None:
        return "暂无清单"
    filled = len(checklist.filled())
    total = len(checklist.slots)
    if done:
        return f"已掌握 {filled} 项，待补充 {total - filled} 项。"
    return f"已知 {filled} / 共 {total}"


_DEEP_QUESTION_PREFIX = "deep:"


def _build_qa_queue(live) -> tuple[list[str], dict[str, str]]:
    """Build the one-at-a-time Q&A queue from empty slots plus deep questions."""
    pending: list[str] = []
    deep_question_by_key: dict[str, str] = {}
    checklist = getattr(live, "checklist", None)
    if checklist is not None:
        pending.extend(slot.key for slot in checklist.missing())
    for index, question in enumerate(live.deep_questions()):
        key = f"{_DEEP_QUESTION_PREFIX}{index}"
        pending.append(key)
        deep_question_by_key[key] = question
    return pending, deep_question_by_key


def _ask_next_question(
    live,
    qa_pending: list[str],
    player,
    deep_question_by_key: dict[str, str] | None = None,
) -> None:
    """Ask about the first remaining slot or deep-reading question."""
    if not qa_pending:
        return
    key = qa_pending[0]
    deep_questions = deep_question_by_key or {}
    question = deep_questions.get(key, key)
    if key not in deep_questions and live.checklist is not None:
        for slot in live.checklist.slots:
            if slot.key == key:
                question = slot.description or key
                break
    print(f"助手: {question}")
    if player is not None:
        player.enqueue(question)


# Clause boundaries (incl. commas) let us start speaking as early as possible.
_CLAUSE_BOUNDARIES = "。！？!?，,、；;：:\n"
# The first clause flushes as soon as it forms (start talking ASAP); later
# clauses wait for a slightly longer chunk so playback stays smooth. Silence is
# trimmed from every clip (EdgeTTS), so short first clauses no longer feel choppy.
_FIRST_CLAUSE_MIN = 2
_LATER_CLAUSE_MIN = 12


def _respond(live, text: str, player) -> str:
    """Stream one assistant reply, speaking each clause as soon as it forms.

    The first clause is flushed to speech the moment it ends on punctuation, so
    the voice starts almost as soon as the text does; later clauses are spoken
    as they stream while synthesis runs ahead. Per-clip silence is trimmed, so
    speaking clause-by-clause stays smooth instead of choppy.
    """
    speak = player is not None
    print("助手: ", end="", flush=True)
    chunks: list[str] = []
    buffer = ""  # accumulates text not yet spoken
    spoken_any = False
    for chunk in live.stream_user_message(text):
        print(chunk, end="", flush=True)
        chunks.append(chunk)
        if speak:
            buffer += chunk
            min_len = _LATER_CLAUSE_MIN if spoken_any else _FIRST_CLAUSE_MIN
            cut = _last_clause_end(buffer)
            if cut is not None and len(buffer[: cut + 1].strip()) >= min_len:
                clause = buffer[: cut + 1].strip()
                buffer = buffer[cut + 1:]
                if clause:
                    player.enqueue(clause)
                    spoken_any = True
    print()
    reply = "".join(chunks).strip() or "我在听，你继续。"
    if speak:
        tail = buffer.strip()
        if tail:
            player.enqueue(tail)
        elif not chunks:
            player.enqueue(reply)
    return reply


def _last_clause_end(text: str) -> int | None:
    """Return the index of the last clause-boundary char, or None."""
    for i in range(len(text) - 1, -1, -1):
        if text[i] in _CLAUSE_BOUNDARIES:
            return i
    return None


def _build_live_workflow_session():
    from cybercolleague.workflow import WorkflowSession

    return WorkflowSession()


def _build_live_scheduler(session, capture_store):
    from cybercolleague.context import ContextItem, ScreenObserver
    from cybercolleague.workflow import ObservationIngestor, ObservationScheduler

    def on_new_material(items: list[ContextItem]) -> None:
        # Quietly note that the screen changed. The actual screen content is
        # read on demand by attaching the frame to the chat request, so there
        # is no per-frame VLM text to print here.
        if items:
            print("[观察到屏幕变化]")

    # Lightweight background observation: capture frames into the shared store
    # and dedupe by diff, but do NOT call the VLM on every frame (a slow
    # per-frame network call that floods the REPL and burns tokens). The screen
    # is read on demand when the user's message points at it.
    observer = ScreenObserver(use_vision=False, capture_store=capture_store)
    ingestor = ObservationIngestor(session=session, observer=observer)
    return ObservationScheduler(
        ingestor=ingestor,
        interval_seconds=5.0,
        on_new_material=on_new_material,
    )


def _make_screen_ingest_callback(live, task_state):
    """Build an on_new_material callback that feeds screen frames into the task.

    In task mode, each newly observed screen frame is read back from the capture
    store and ingested into the rolling checklist, so what the user shows on
    screen also fills task slots. Otherwise it just notes the change.
    """

    def on_new_material(items) -> None:
        if not items:
            return
        if not task_state[0]:
            print("[观察到屏幕变化]")
            return
        for item in items:
            capture_id = item.metadata.get("capture_id") if item.metadata else None
            image_bytes = live.screen_image_for(capture_id) if capture_id else None
            if image_bytes is not None:
                live.ingest_async(text="（屏幕画面）", image_bytes_list=[image_bytes])
                print(f"👁 已收到屏幕画面（后台整理中，待处理 {live.pending_intake()} 段）")
            else:
                print("[观察到屏幕变化]")

    return on_new_material


if __name__ == "__main__":
    main()
