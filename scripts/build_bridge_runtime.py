"""Build and verify the standalone CyberColleague desktop bridge."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BRIDGE_NAME = "cybercolleague-bridge"
PING_REQUEST = '{"id": 1, "method": "ping", "params": {}}\n'


def build_bridge_runtime(
    *,
    project_root: Path,
    output_dir: Path,
    executable_suffix: str | None = None,
) -> Path:
    """Build the bridge for the current platform and verify its JSON-RPC contract."""
    project_root = project_root.resolve()
    output_dir = output_dir.resolve()
    suffix = (
        executable_suffix
        if executable_suffix is not None
        else (".exe" if sys.platform == "win32" else "")
    )
    artifact = output_dir / f"{BRIDGE_NAME}{suffix}"
    output_dir.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--name",
            BRIDGE_NAME,
            "--hidden-import",
            "faster_whisper",
            "--hidden-import",
            "sounddevice",
            "--exclude-module",
            "torch",
            "--exclude-module",
            "tensorflow",
            "--exclude-module",
            "transformers",
            "--exclude-module",
            "scipy",
            "--exclude-module",
            "nltk",
            "--exclude-module",
            "pytest",
            "--exclude-module",
            "tkinter",
            "--exclude-module",
            "onnxruntime",
            "--paths",
            str(project_root),
            "--distpath",
            str(output_dir),
            "--workpath",
            str(project_root / "build" / "pyinstaller-work"),
            "--specpath",
            str(project_root / "build" / "pyinstaller-spec"),
            str(project_root / "cybercolleague" / "bridge.py"),
        ],
        check=True,
    )
    if not artifact.is_file():
        raise FileNotFoundError(f"PyInstaller did not create the expected bridge: {artifact}")

    result = subprocess.run(
        [str(artifact)],
        input=PING_REQUEST,
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    )
    response = json.loads(result.stdout)
    if response != {"id": 1, "ok": True, "result": {"pong": True}}:
        raise RuntimeError(f"Unexpected bridge smoke-test response: {response!r}")
    return artifact


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=project_root / "stage3-app" / "build" / "cybercolleague-runtime",
    )
    args = parser.parse_args()
    artifact = build_bridge_runtime(project_root=project_root, output_dir=args.output_dir)
    print(artifact)


if __name__ == "__main__":
    main()
