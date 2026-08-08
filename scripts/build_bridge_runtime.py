"""Build and verify the standalone CyberColleague desktop bridge."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

BRIDGE_NAME = "cybercolleague-bridge"
PING_REQUEST = '{"id": 1, "method": "ping", "params": {}}\n'
WHISPER_MODEL_DIRECTORY = "faster-whisper-large-v3-turbo"
WHISPER_MODEL_REPOSITORY = "deepdml/faster-whisper-large-v3-turbo-ct2"
WHISPER_REQUIRED_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.json", "vocabulary.txt", "preprocessor_config.json")


def bundle_whisper_model(
    output_dir: Path,
    *,
    snapshot_download_fn: Callable[..., str] | None = None,
) -> Path:
    """Copy the open-source bilingual ASR model into the packaged runtime."""
    output_dir = output_dir.resolve()
    target = output_dir / WHISPER_MODEL_DIRECTORY
    if _model_is_complete(target):
        return target

    if snapshot_download_fn is None:
        from huggingface_hub import snapshot_download

        snapshot_download_fn = snapshot_download
    snapshot = Path(
        snapshot_download_fn(
            repo_id=WHISPER_MODEL_REPOSITORY,
            allow_patterns=["*.json", "*.bin", "*.txt", "*.md"],
        )
    )
    if not _model_is_complete(snapshot):
        raise FileNotFoundError(
            f"Whisper model snapshot is incomplete: missing model.bin, config.json, "
            f"tokenizer.json, or vocabulary file"
        )

    temporary_target = output_dir / f".{WHISPER_MODEL_DIRECTORY}.tmp"
    if temporary_target.exists():
        shutil.rmtree(temporary_target)
    shutil.copytree(snapshot, temporary_target)
    if target.exists():
        shutil.rmtree(target)
    temporary_target.replace(target)
    return target


_MODEL_CORE_FILES = ("config.json", "model.bin", "tokenizer.json")


def _model_is_complete(path: Path) -> bool:
    if not all(
        (path / name).is_file() and (path / name).stat().st_size > 0
        for name in _MODEL_CORE_FILES
    ):
        return False
    # Vocabulary: CT2 models use .json, older ones use .txt
    return (
        (path / "vocabulary.json").is_file() or (path / "vocabulary.txt").is_file()
    )


def build_bridge_runtime(
    *,
    project_root: Path,
    output_dir: Path,
    executable_suffix: str | None = None,
    bundle_model: bool = True,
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
            "--collect-data",
            "faster_whisper",
            "--hidden-import",
            "doubao_speech",
            "--hidden-import",
            "funasr_onnx",
            "--collect-data",
            "funasr_onnx",
            "--hidden-import",
            "sounddevice",
            "--hidden-import",
            "onnxruntime",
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
    if bundle_model:
        bundle_whisper_model(output_dir)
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
