"""Tests for the standalone desktop bridge build."""

import sys
from types import SimpleNamespace
from unittest.mock import call, patch

from scripts.build_bridge_runtime import build_bridge_runtime


def test_build_bridge_runtime_uses_platform_artifact_and_smoke_tests_it(tmp_path):
    output_dir = tmp_path / "runtime"
    artifact = output_dir / "cybercolleague-bridge"

    def fake_run(command, **kwargs):
        if "PyInstaller" in command:
            output_dir.mkdir(parents=True, exist_ok=True)
            artifact.touch()
            return SimpleNamespace(stdout="")
        return SimpleNamespace(stdout='{"id":1,"ok":true,"result":{"pong":true}}\n')

    with patch("scripts.build_bridge_runtime.subprocess.run", side_effect=fake_run) as run:
        built = build_bridge_runtime(
            project_root=tmp_path,
            output_dir=output_dir,
            executable_suffix="",
        )

    assert built == artifact
    build_command = run.call_args_list[0].args[0]
    assert build_command[:3] == [sys.executable, "-m", "PyInstaller"]
    assert build_command[-1] == str(tmp_path / "cybercolleague" / "bridge.py")
    assert run.call_args_list[0].kwargs == {"check": True}
    option_pairs = set(zip(build_command, build_command[1:], strict=False))
    for required_pair in (
        ("--hidden-import", "sounddevice"),
        ("--hidden-import", "onnxruntime"),
        ("--collect-all", "opencc"),
        ("--exclude-module", "torch"),
        ("--exclude-module", "tensorflow"),
        ("--paths", str(tmp_path)),
        ("--distpath", str(output_dir)),
    ):
        assert required_pair in option_pairs

    assert run.call_args_list[-1] == call(
        [str(artifact)],
        input='{"id": 1, "method": "ping", "params": {}}\n',
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    )


def test_build_bridge_runtime_verifies_windows_executable_name(tmp_path):
    output_dir = tmp_path / "runtime"
    artifact = output_dir / "cybercolleague-bridge.exe"

    def fake_run(command, **kwargs):
        if "PyInstaller" in command:
            output_dir.mkdir(parents=True, exist_ok=True)
            artifact.touch()
            return SimpleNamespace(stdout="")
        return SimpleNamespace(stdout='{"id":1,"ok":true,"result":{"pong":true}}\n')

    with patch("scripts.build_bridge_runtime.subprocess.run", side_effect=fake_run) as run:
        built = build_bridge_runtime(
            project_root=tmp_path,
            output_dir=output_dir,
            executable_suffix=".exe",
        )

    assert built == artifact
    assert run.call_args_list[-1] == call(
        [str(artifact)],
        input='{"id": 1, "method": "ping", "params": {}}\n',
        text=True,
        capture_output=True,
        timeout=30,
        check=True,
    )
