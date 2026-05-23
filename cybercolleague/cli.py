"""CLI entry point for CyberColleague."""

import argparse
import asyncio
import sys

from structlog import get_logger

from cybercolleague.config import get_settings
from cybercolleague.logging_config import configure_logging
from cybercolleague.ui.main import app

logger = get_logger(__name__)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="CyberColleague - AI Meeting Assistant"
    )
    parser.add_argument(
        "--host", default="0.0.0.0", help="Server host"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Server port"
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
    server_parser.add_argument("--host", default="0.0.0.0")
    server_parser.add_argument("--port", type=int, default=8000)

    # Meeting command
    meeting_parser = subparsers.add_parser("meeting", help="Meeting operations")
    meeting_parser.add_argument("action", choices=["join", "leave", "list"])
    meeting_parser.add_argument("--url", help="Meeting URL")
    meeting_parser.add_argument("--platform", default="zoom", help="Meeting platform")
    meeting_parser.add_argument("--id", help="Meeting ID")

    args = parser.parse_args()

    if args.version:
        from cybercolleague import __version__
        print(f"CyberColleague {__version__}")
        return

    # Configure logging
    configure_logging(args.log_level)
    settings = get_settings()

    if args.command == "server" or args.command is None:
        import uvicorn
        logger.info(
            "Starting CyberColleague server",
            host=args.host,
            port=args.port,
        )
        uvicorn.run(app, host=args.host, port=args.port)

    elif args.command == "meeting":
        asyncio.run(handle_meeting_command(args))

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


if __name__ == "__main__":
    main()
