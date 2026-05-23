"""File operation tools."""

from pathlib import Path


def read_file(path: str) -> str:
    """Read content from a file."""
    file_path = Path(path)
    if not file_path.exists():
        return f"Error: File not found: {path}"
    try:
        return file_path.read_text(encoding="utf-8")
    except Exception as e:
        return f"Error reading file: {e}"


def write_file(path: str, content: str) -> str:
    """Write content to a file."""
    file_path = Path(path)
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        return f"File written: {path}"
    except Exception as e:
        return f"Error writing file: {e}"
