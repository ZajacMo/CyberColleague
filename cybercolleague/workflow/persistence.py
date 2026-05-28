"""Persistence helpers for workflow snapshots."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .session import WorkflowSession
from .snapshot import WorkflowSnapshot, restore_workflow_session


def get_workflow_store_dir(base_dir: Path | None = None) -> Path:
    """Return the directory used to store workflow snapshots."""
    if base_dir is None:
        from cybercolleague.config import get_settings

        root = get_settings().data_dir
    else:
        root = base_dir
    path = Path(root) / "workflows"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_snapshot_path(session_id: str, base_dir: Path | None = None) -> Path:
    """Return the path for a workflow session snapshot."""
    safe_id = _safe_session_id(session_id)
    return get_workflow_store_dir(base_dir) / f"{safe_id}.json"


def save_workflow_snapshot(
    snapshot: WorkflowSnapshot,
    *,
    base_dir: Path | None = None,
) -> Path:
    """Persist a workflow snapshot as JSON and return the written path."""
    data = snapshot.to_dict()
    session_id = data["work"]["id"]
    path = get_snapshot_path(session_id, base_dir)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return path


def load_workflow_snapshot_data(
    session_id: str,
    *,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """Load a persisted workflow snapshot as raw JSON data."""
    path = get_snapshot_path(session_id, base_dir)
    if not path.exists():
        raise FileNotFoundError(f"Workflow snapshot not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_workflow_session(
    session_id: str,
    *,
    base_dir: Path | None = None,
) -> WorkflowSession:
    """Load a persisted workflow snapshot and restore its session."""
    return restore_workflow_session(
        load_workflow_snapshot_data(session_id, base_dir=base_dir)
    )


def list_workflow_snapshots(*, base_dir: Path | None = None) -> list[dict[str, Any]]:
    """List saved workflow snapshots with lightweight metadata."""
    store_dir = get_workflow_store_dir(base_dir)
    snapshots = []
    for path in sorted(store_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        work = data.get("work", {})
        context = data.get("context", {})
        events = data.get("events", {})
        turn = data.get("turn") or {}
        snapshots.append(
            {
                "session_id": work.get("id", path.stem),
                "goal": work.get("goal", ""),
                "status": work.get("status", ""),
                "turn": turn.get("kind", ""),
                "next_step": turn.get("next_step_title", ""),
                "context_count": len(context.get("items", [])),
                "event_count": len(events.get("events", [])),
                "path": str(path),
                "created_at": data.get("created_at", ""),
                "updated_at": work.get("updated_at", ""),
            }
        )
    return snapshots


def delete_workflow_snapshot(
    session_id: str,
    *,
    base_dir: Path | None = None,
) -> bool:
    """Delete a saved workflow snapshot. Returns True when a file was removed."""
    path = get_snapshot_path(session_id, base_dir)
    if not path.exists():
        return False
    path.unlink()
    return True


def _safe_session_id(session_id: str) -> str:
    safe = "".join(ch for ch in session_id if ch.isalnum() or ch in {"-", "_"})
    if not safe:
        raise ValueError("session_id must contain at least one safe character")
    return safe
