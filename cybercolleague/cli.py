"""CLI entry point for CyberColleague."""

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
