"""Run the CyberColleague workflow API smoke flow."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cybercolleague.workflow.api_smoke import run_workflow_api_smoke


def main() -> None:
    """Run the API smoke flow and print JSON output."""
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        result = run_workflow_api_smoke()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
