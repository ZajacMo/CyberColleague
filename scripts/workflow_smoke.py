"""Run the CyberColleague workflow smoke flow."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cybercolleague.workflow.smoke import run_workflow_smoke


def main() -> None:
    """Run the smoke flow and print JSON output."""
    print(json.dumps(run_workflow_smoke(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
