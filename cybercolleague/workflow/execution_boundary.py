"""Dimensional execution boundaries for workflow actions.

The boundary records per-dimension whether the assistant should ask the
user before executing. A new session defaults to executing routine work
autonomously while pausing for spend, deploy, and external-message actions.

The previous behavior stored a single free-text answer in
``known_facts["execution_boundary"]`` and matched a confirmation keyword
against the whole sentence. A string is still accepted as a legacy
fallback so older snapshots keep working.
"""

from __future__ import annotations

from typing import Any


ALLOWED_DIMENSIONS = (
    "file_change",
    "run_command",
    "spend_money",
    "deploy",
    "external_message",
)

DEFAULT_BOUNDARY: dict[str, str] = {
    "file_change": "auto",
    "run_command": "auto",
    "spend_money": "ask",
    "deploy": "ask",
    "external_message": "ask",
}

DEFAULT_DIMENSION = "file_change"

_LEGACY_CONFIRMATION_TERMS = (
    "ask",
    "before",
    "confirm",
    "approval",
    "review",
    "先问",
    "确认",
    "审核",
    "批准",
)


def normalize_boundary(value: Any) -> dict[str, str]:
    """Return a complete dimension→mode dict for any stored boundary value."""
    if isinstance(value, dict):
        merged = dict(DEFAULT_BOUNDARY)
        for dimension, mode in value.items():
            if dimension in ALLOWED_DIMENSIONS and mode in {"auto", "ask"}:
                merged[dimension] = mode
        return merged
    if isinstance(value, str) and value.strip():
        legacy_mode = "ask" if _matches_legacy_confirmation(value) else "auto"
        return {dimension: legacy_mode for dimension in ALLOWED_DIMENSIONS} | {
            "spend_money": "ask",
            "deploy": "ask",
            "external_message": "ask",
        }
    return dict(DEFAULT_BOUNDARY)


def requires_confirmation(
    boundary_value: Any,
    *,
    dimension: str = DEFAULT_DIMENSION,
) -> bool:
    """Return True when the given dimension is configured to ask the user."""
    if dimension not in ALLOWED_DIMENSIONS:
        dimension = DEFAULT_DIMENSION
    return normalize_boundary(boundary_value).get(dimension) == "ask"


def _matches_legacy_confirmation(value: str) -> bool:
    normalized = value.lower()
    return any(term in normalized for term in _LEGACY_CONFIRMATION_TERMS)
