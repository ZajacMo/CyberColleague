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
        "--tier",
        choices=["free", "pro"],
        help="Override configured product tier for this live session",
    )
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
    from cybercolleague.capabilities import capabilities_for_tier, current_capabilities
    from cybercolleague.workflow import ClarificationStyle, LiveSession

    tier = _live_tier(args)
    caps = capabilities_for_tier(tier) if getattr(args, "tier", None) else current_capabilities()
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
    voice_input = None
    if caps.can_voice_input:
        from cybercolleague.voice import VoiceInput

        voice_input = VoiceInput()
    tts = None
    if voice_reply:
        from cybercolleague.voice import default_tts

        tts = default_tts()
    print(_live_start_message(tier, caps, voice_reply=voice_reply, screen_enabled=scheduler is not None))
    live.start()
    recording = False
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
                    print(f"你（语音）: {speech_text}")
                    _respond(live, speech_text, tts, voice_reply)
                else:
                    print("没听清，再说一次")
                continue

            if not text:
                continue
            if text == "/quit":
                break
            if text == "/read":
                questions = live.enter_reading(style=style)
                if questions:
                    for question in questions:
                        print(f"助手: {question}")
                else:
                    print("助手: 我暂时没有要追问的问题。")
                continue
            if text.startswith("/voice"):
                if not caps.can_voice_reply:
                    print("语音朗读是 Pro 功能，免费版请直接打字")
                    continue
                parts = text.split()
                if len(parts) == 2 and parts[1] in {"on", "off"}:
                    voice_reply = parts[1] == "on"
                    if voice_reply and tts is None:
                        tts = default_tts()
                    print(f"助手朗读已{'开启' if voice_reply else '关闭'}。")
                else:
                    print("用法: /voice on 或 /voice off")
                continue
            if text == "/say":
                if not caps.can_voice_input or voice_input is None:
                    print("语音是 Pro 功能，免费版请直接打字")
                    continue
                if not voice_input.start():
                    print("麦克风不可用，请直接打字")
                    continue
                # Pause background screen observation while recording so its
                # output does not interleave with the prompt.
                live.stop()
                recording = True
                print("🎤 录音中… 再按一次回车停止")
                continue
            _respond(live, text, tts, voice_reply)
    finally:
        live.stop()


def _live_tier(args: argparse.Namespace) -> str:
    """Return the live tier from CLI override or settings."""
    override = getattr(args, "tier", None)
    if override:
        return override
    try:
        from cybercolleague.config import get_settings

        return getattr(get_settings(), "tier", "free")
    except Exception:  # noqa: BLE001 - live should degrade safely to free.
        return "free"


def _live_start_message(tier: str, caps, *, voice_reply: bool, screen_enabled: bool) -> str:
    """Build the live REPL start message."""
    normalized_tier = tier.strip().lower() if tier else "free"
    if not caps.can_voice_input and not caps.can_voice_reply and not caps.can_see_screen:
        return "Live session (tier=free). 可用: 打字。语音/看屏为 Pro 功能。"

    abilities = ["打字"]
    if caps.can_voice_input:
        abilities.append("/say语音")
    if caps.can_voice_reply:
        abilities.append("/voice朗读" if voice_reply else "/voice朗读(关闭)")
    if caps.can_see_screen:
        abilities.append("看屏" if screen_enabled else "看屏(关闭)")
    return f"Live session (tier={normalized_tier}). 可用: {' '.join(abilities)}。"


def _respond(live, text: str, tts, voice_reply: bool) -> str:
    """Print one assistant reply and optionally read it aloud."""
    reply = live.on_user_message(text)
    print(f"助手: {reply}")
    if voice_reply and reply and tts is not None:
        tts.speak(reply)
    return reply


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


if __name__ == "__main__":
    main()
