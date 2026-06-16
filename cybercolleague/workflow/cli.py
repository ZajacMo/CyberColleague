"""CLI helpers for workflow service operations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from cybercolleague.context import ContextImportance, ContextRole, ContextSource

from .brain import BrainMemoryLayer, BrainPhase
from .service import WorkflowService, WorkflowServiceResult


def add_workflow_parser(subparsers: argparse._SubParsersAction) -> None:
    """Register workflow subcommands on the main CLI parser."""
    parser = subparsers.add_parser("workflow", help="Workflow operations")

    workflow_subparsers = parser.add_subparsers(dest="workflow_action")

    start = workflow_subparsers.add_parser("start", help="Start a workflow")
    _add_common_options(start)
    start.add_argument("--goal", default="", help="Initial workflow goal")

    brain_start = workflow_subparsers.add_parser("brain-start", help="Start a shared brain session")
    _add_common_options(brain_start)
    brain_start.add_argument("--goal", default="", help="Initial brain goal")

    list_parser = workflow_subparsers.add_parser("list", help="List workflows")
    _add_common_options(list_parser)

    delete = workflow_subparsers.add_parser("delete", help="Delete a workflow")
    _add_common_options(delete)
    delete.add_argument("--id", required=True, help="Workflow session id")

    advance = workflow_subparsers.add_parser("advance", help="Advance a workflow")
    _add_common_options(advance)
    advance.add_argument("--id", required=True, help="Workflow session id")

    goal = workflow_subparsers.add_parser("goal", help="Update a workflow goal")
    _add_common_options(goal)
    goal.add_argument("--id", required=True, help="Workflow session id")
    goal.add_argument("--text", required=True, help="New workflow goal")

    status = workflow_subparsers.add_parser("status", help="Show workflow status")
    _add_common_options(status)
    status.add_argument("--id", required=True, help="Workflow session id")

    activity = workflow_subparsers.add_parser("activity", help="Show workflow activity")
    _add_common_options(activity)
    activity.add_argument("--id", required=True, help="Workflow session id")
    activity.add_argument("--limit", type=int, default=20, help="Number of events to show")

    next_action = workflow_subparsers.add_parser("next", help="Show next workflow action")
    _add_common_options(next_action)
    next_action.add_argument("--id", required=True, help="Workflow session id")

    handoff = workflow_subparsers.add_parser("handoff", help="Show workflow handoff package")
    _add_common_options(handoff)
    handoff.add_argument("--id", required=True, help="Workflow session id")
    handoff.add_argument("--activity-limit", type=int, default=10, help="Recent events to include")
    handoff.add_argument("--context-limit", type=int, default=8, help="Context items to include")

    resume = workflow_subparsers.add_parser("resume", help="Resume the latest or selected workflow")
    _add_common_options(resume)
    resume.add_argument("--id", default="", help="Workflow session id; defaults to latest")
    resume.add_argument("--activity-limit", type=int, default=10, help="Recent events to include")
    resume.add_argument("--context-limit", type=int, default=8, help="Context items to include")

    brain_handoff = workflow_subparsers.add_parser("brain-handoff", help="Show shared brain handoff")
    _add_common_options(brain_handoff)
    brain_handoff.add_argument("--id", default="", help="Workflow session id; defaults to latest")

    brain_phase = workflow_subparsers.add_parser("brain-phase", help="Switch shared brain phase")
    _add_common_options(brain_phase)
    brain_phase.add_argument("--id", required=True, help="Workflow session id")
    brain_phase.add_argument(
        "--phase",
        required=True,
        choices=[phase.value for phase in BrainPhase],
        help="Brain phase",
    )

    brain_memory = workflow_subparsers.add_parser("brain-memory", help="Write shared brain memory")
    _add_common_options(brain_memory)
    brain_memory.add_argument("--id", required=True, help="Workflow session id")
    brain_memory.add_argument("--text", required=True, help="Memory content")
    brain_memory.add_argument(
        "--layer",
        required=True,
        choices=[layer.value for layer in BrainMemoryLayer],
        help="Brain memory layer",
    )
    brain_memory.add_argument(
        "--phase",
        choices=[phase.value for phase in BrainPhase],
        help="Brain phase; defaults to current phase",
    )
    brain_memory.add_argument("--title", default="", help="Memory title")
    brain_memory.add_argument(
        "--role",
        default=ContextRole.IMPORTANT_NOTE.value,
        choices=[role.value for role in ContextRole],
    )
    brain_memory.add_argument(
        "--source",
        default=ContextSource.USER_TEXT.value,
        choices=[source.value for source in ContextSource],
    )
    brain_memory.add_argument(
        "--importance",
        default=ContextImportance.MEDIUM.value,
        choices=[importance.value for importance in ContextImportance],
    )
    brain_memory.add_argument("--unpinned", action="store_true", help="Do not pin this memory")

    show = workflow_subparsers.add_parser("show", help="Show full workflow snapshot")
    _add_common_options(show)
    show.add_argument("--id", required=True, help="Workflow session id")

    context = workflow_subparsers.add_parser("context", help="Add user context")
    _add_common_options(context)
    context.add_argument("--id", required=True, help="Workflow session id")
    context.add_argument("--text", required=True, help="Context text")
    context.add_argument("--title", default="", help="Context title")
    context.add_argument(
        "--role",
        default=ContextRole.IMPORTANT_NOTE.value,
        choices=[role.value for role in ContextRole],
    )
    context.add_argument(
        "--importance",
        default=ContextImportance.HIGH.value,
        choices=[importance.value for importance in ContextImportance],
    )
    context.add_argument("--unpinned", action="store_true", help="Do not pin this context")

    context_pin = workflow_subparsers.add_parser("context-pin", help="Pin or unpin context")
    _add_common_options(context_pin)
    context_pin.add_argument("--id", required=True, help="Workflow session id")
    context_pin.add_argument("--item", required=True, help="Context item id")
    context_pin.add_argument("--unpinned", action="store_true", help="Unpin instead of pin")

    context_update = workflow_subparsers.add_parser(
        "context-update",
        help="Update context role, importance, pin state, or note",
    )
    _add_common_options(context_update)
    context_update.add_argument("--id", required=True, help="Workflow session id")
    context_update.add_argument("--item", required=True, help="Context item id")
    context_update.add_argument(
        "--role",
        choices=[role.value for role in ContextRole],
        help="How this context should be used",
    )
    context_update.add_argument(
        "--importance",
        choices=[importance.value for importance in ContextImportance],
        help="How important this context is",
    )
    pin_group = context_update.add_mutually_exclusive_group()
    pin_group.add_argument("--pinned", action="store_true", help="Pin this context")
    pin_group.add_argument("--unpinned", action="store_true", help="Unpin this context")
    context_update.add_argument("--note", default="", help="Append a user note to this context")

    answer = workflow_subparsers.add_parser("answer", help="Answer a workflow question")
    _add_common_options(answer)
    answer.add_argument("--id", required=True, help="Workflow session id")
    answer.add_argument("--question", required=True, help="Question id")
    answer.add_argument("--answer", required=True, help="Answer text")

    reference = workflow_subparsers.add_parser("reference", help="Add a workflow reference")
    _add_common_options(reference)
    reference.add_argument("--id", required=True, help="Workflow session id")
    reference.add_argument(
        "--source",
        default=ContextSource.UNKNOWN.value,
        choices=[source.value for source in ContextSource],
        help="Reference source type; inferred from path/title when omitted",
    )
    reference.add_argument("--text", required=True, help="Reference summary")
    reference.add_argument("--title", default="", help="Reference title")
    reference.add_argument("--path", default="", help="Reference URI or local path")
    reference.add_argument("--mime-type", default="", help="Optional MIME type for source inference")
    reference.add_argument(
        "--role",
        default=ContextRole.REFERENCE.value,
        choices=[role.value for role in ContextRole],
    )
    reference.add_argument(
        "--importance",
        default=ContextImportance.MEDIUM.value,
        choices=[importance.value for importance in ContextImportance],
    )
    reference.add_argument("--pinned", action="store_true", help="Pin this reference")

    opened = workflow_subparsers.add_parser("open", help="Record an opened resource")
    _add_common_options(opened)
    opened.add_argument("--id", required=True, help="Workflow session id")
    opened.add_argument(
        "--source",
        default=ContextSource.UNKNOWN.value,
        choices=[source.value for source in ContextSource],
        help="Resource source type; inferred from path/title when omitted",
    )
    opened.add_argument("--title", default="", help="Resource title")
    opened.add_argument("--path", default="", help="Resource URI or local path")
    opened.add_argument("--text", default="", help="What the user said about this resource")
    opened.add_argument("--mime-type", default="", help="Optional MIME type for source inference")
    opened.add_argument(
        "--role",
        default=ContextRole.REFERENCE.value,
        choices=[role.value for role in ContextRole],
        help="How this resource should be used in the workflow",
    )
    opened.add_argument(
        "--importance",
        default=ContextImportance.MEDIUM.value,
        choices=[importance.value for importance in ContextImportance],
    )
    opened.add_argument("--pinned", action="store_true", help="Pin this resource")

    checkpoint = workflow_subparsers.add_parser("checkpoint", help="Record workflow progress")
    _add_common_options(checkpoint)
    checkpoint.add_argument("--id", required=True, help="Workflow session id")
    checkpoint.add_argument("--text", required=True, help="Checkpoint summary")
    checkpoint.add_argument("--title", default="Workflow checkpoint", help="Checkpoint title")
    checkpoint.add_argument(
        "--importance",
        default=ContextImportance.HIGH.value,
        choices=[importance.value for importance in ContextImportance],
    )
    checkpoint.add_argument("--completed-step", default="", help="Optional completed step label")

    tool_request = workflow_subparsers.add_parser("tool-request", help="Record a tool request")
    _add_common_options(tool_request)
    tool_request.add_argument("--id", required=True, help="Workflow session id")
    tool_request.add_argument("--tool", required=True, help="Tool name")
    tool_request.add_argument("--summary", default="", help="Tool request summary")
    tool_request.add_argument("--reason", default="", help="Reason for using this tool")
    tool_request.add_argument("--input-preview", default="", help="Short preview of tool input")
    tool_request.add_argument("--correlation-id", default="", help="Optional request/result id")

    tool_result = workflow_subparsers.add_parser("tool-result", help="Record a tool result")
    _add_common_options(tool_result)
    tool_result.add_argument("--id", required=True, help="Workflow session id")
    tool_result.add_argument("--tool", required=True, help="Tool name")
    tool_result.add_argument("--summary", required=True, help="Tool result summary")
    tool_result.add_argument("--output-preview", default="", help="Short preview of tool output")
    tool_result.add_argument("--correlation-id", default="", help="Optional request/result id")
    tool_result.add_argument("--failed", action="store_true", help="Mark the tool result as failed")

    verification = workflow_subparsers.add_parser("verification", help="Record verification")
    _add_common_options(verification)
    verification.add_argument("--id", required=True, help="Workflow session id")
    verification.add_argument("--summary", required=True, help="Verification summary")
    verification.add_argument("--evidence", default="", help="Evidence or output checked")
    verification.add_argument("--completed-step", default="", help="Optional completed step label")
    verification.add_argument("--failed", action="store_true", help="Mark verification as failed")

    delivery = workflow_subparsers.add_parser("delivery", help="Record user-facing delivery")
    _add_common_options(delivery)
    delivery.add_argument("--id", required=True, help="Workflow session id")
    delivery.add_argument("--summary", required=True, help="Delivery summary")
    delivery.add_argument("--result-preview", default="", help="Short preview of delivered result")

    review = workflow_subparsers.add_parser("review", help="Record user review decision")
    _add_common_options(review)
    review.add_argument("--id", required=True, help="Workflow session id")
    review.add_argument("--summary", required=True, help="Review summary")
    review.add_argument(
        "--decision",
        required=True,
        choices=["approved", "changes_requested", "blocked", "rejected"],
        help="User review decision",
    )
    review.add_argument("--next-step", default="", help="Follow-up question or change request")


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--base-dir",
        help="Override workflow storage base directory",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full JSON output",
    )


def handle_workflow_command(args: argparse.Namespace) -> None:
    """Execute a workflow CLI command."""
    service = WorkflowService(
        base_dir=Path(args.base_dir) if args.base_dir else None,
    )
    action = args.workflow_action

    if action == "start":
        _print_result(service.start_workflow(goal=args.goal), args.json)
    elif action == "brain-start":
        _print_result(service.start_brain(goal=args.goal), args.json)
    elif action == "list":
        _print_json({"workflows": service.list_workflows()})
    elif action == "delete":
        deleted = service.delete_workflow(args.id)
        _print_json({"session_id": args.id, "deleted": deleted})
    elif action == "advance":
        _print_result(service.advance_workflow(args.id), args.json)
    elif action == "goal":
        _print_result(service.update_goal(args.id, args.text), args.json)
    elif action == "status":
        _print_json(service.get_status(args.id))
    elif action == "activity":
        _print_json(service.get_activity(args.id, limit=args.limit))
    elif action == "next":
        _print_json(service.get_next_action(args.id))
    elif action == "handoff":
        _print_json(
            service.get_handoff(
                args.id,
                activity_limit=args.activity_limit,
                context_limit=args.context_limit,
            )
        )
    elif action == "resume":
        _print_json(
            service.resume_workflow(
                args.id,
                activity_limit=args.activity_limit,
                context_limit=args.context_limit,
            )
        )
    elif action == "brain-handoff":
        _print_json(service.get_brain_handoff(args.id))
    elif action == "brain-phase":
        _print_result(
            service.set_brain_phase(args.id, BrainPhase(args.phase)),
            args.json,
        )
    elif action == "brain-memory":
        _print_result(
            service.remember_brain_memory(
                args.id,
                args.text,
                layer=BrainMemoryLayer(args.layer),
                phase=BrainPhase(args.phase) if args.phase else None,
                title=args.title,
                role=ContextRole(args.role),
                source=ContextSource(args.source),
                importance=ContextImportance(args.importance),
                pinned=not args.unpinned,
            ),
            args.json,
        )
    elif action == "show":
        _print_json(service.get_snapshot(args.id))
    elif action == "context":
        _print_result(
            service.add_context(
                args.id,
                args.text,
                title=args.title,
                role=ContextRole(args.role),
                importance=ContextImportance(args.importance),
                pinned=not args.unpinned,
            ),
            args.json,
        )
    elif action == "context-pin":
        _print_result(
            service.set_context_pin(
                args.id,
                args.item,
                pinned=not args.unpinned,
            ),
            args.json,
        )
    elif action == "context-update":
        pinned = True if args.pinned else False if args.unpinned else None
        _print_result(
            service.update_context_item(
                args.id,
                args.item,
                role=ContextRole(args.role) if args.role else None,
                importance=(
                    ContextImportance(args.importance)
                    if args.importance
                    else None
                ),
                pinned=pinned,
                note=args.note,
            ),
            args.json,
        )
    elif action == "answer":
        _print_result(
            service.answer_question(args.id, args.question, args.answer),
            args.json,
        )
    elif action == "reference":
        _print_result(
            service.add_reference(
                args.id,
                source=ContextSource(args.source),
                content=args.text,
                title=args.title,
                uri_or_path=args.path,
                role=ContextRole(args.role),
                importance=ContextImportance(args.importance),
                pinned=args.pinned,
                mime_type=args.mime_type,
            ),
            args.json,
        )
    elif action == "open":
        _print_result(
            service.open_resource(
                args.id,
                source=ContextSource(args.source),
                title=args.title,
                uri_or_path=args.path,
                description=args.text,
                role=ContextRole(args.role),
                importance=ContextImportance(args.importance),
                pinned=args.pinned,
                mime_type=args.mime_type,
            ),
            args.json,
        )
    elif action == "checkpoint":
        _print_result(
            service.record_checkpoint(
                args.id,
                args.text,
                title=args.title,
                importance=ContextImportance(args.importance),
                completed_step=args.completed_step,
            ),
            args.json,
        )
    elif action == "tool-request":
        _print_result(
            service.record_tool_request(
                args.id,
                args.tool,
                summary=args.summary,
                reason=args.reason,
                input_preview=args.input_preview,
                correlation_id=args.correlation_id,
            ),
            args.json,
        )
    elif action == "tool-result":
        _print_result(
            service.record_tool_result(
                args.id,
                args.tool,
                summary=args.summary,
                success=not args.failed,
                output_preview=args.output_preview,
                correlation_id=args.correlation_id,
            ),
            args.json,
        )
    elif action == "verification":
        _print_result(
            service.record_verification(
                args.id,
                args.summary,
                success=not args.failed,
                evidence=args.evidence,
                completed_step=args.completed_step,
            ),
            args.json,
        )
    elif action == "delivery":
        _print_result(
            service.record_delivery(
                args.id,
                args.summary,
                result_preview=args.result_preview,
            ),
            args.json,
        )
    elif action == "review":
        _print_result(
            service.record_review(
                args.id,
                args.summary,
                decision=args.decision,
                next_step=args.next_step,
            ),
            args.json,
        )
    else:
        raise SystemExit("Error: workflow action required")


def _print_result(result: WorkflowServiceResult, full_json: bool) -> None:
    if full_json:
        _print_json(result.to_dict())
        return

    turn = result.turn
    output = {
        "session_id": result.session.work.id,
        "turn": turn.kind.value,
        "next_step": turn.next_step_title,
        "questions": [
            {
                "id": question.id,
                "question": question.question,
                "required": question.required,
                "interrupt_cost": question.interrupt_cost.value,
            }
            for question in turn.questions
        ],
        "saved_path": str(result.saved_path),
    }
    _print_json(output)


def _print_json(data: dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))
