"""Tests for the dependency-light packaged bridge runtime."""

import json
import os
import subprocess
import sys
from pathlib import Path


def test_bridge_ping_runs_without_site_packages(tmp_path):
    """The core desktop bridge must start before optional Python deps are installed."""
    repository_root = Path(__file__).resolve().parents[2]
    request = json.dumps({"id": 1, "method": "ping", "params": {}}) + "\n"
    environment = {
        **os.environ,
        "PYTHONPATH": str(repository_root),
        "PYTHONNOUSERSITE": "1",
    }

    result = subprocess.run(
        [sys.executable, "-S", "-m", "cybercolleague.bridge"],
        input=request,
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env=environment,
        timeout=10,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "id": 1,
        "ok": True,
        "result": {"pong": True},
    }
