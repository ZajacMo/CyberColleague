"""End-to-end smoke for stage-1 (live intake) + stage-2 (deep reading).

Drives a full "senior assigns task to junior" flow against the real LLM,
exercising every seam between modules so we catch integration breakage that
unit tests (which use fakes) cannot:

  start_task -> async ingest several segments (non-blocking) -> drain ->
  ask_missing -> add a real code file as material -> study_materials.

This is a manual/CI smoke, not a unit test: it needs a configured LLM
(KIMI_API_KEY in .env). Run:

    .venv/bin/python scripts/stage12_smoke.py

Exits non-zero if any stage breaks, so it can gate a release.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path


def _load_env() -> None:
    env = Path(__file__).resolve().parent.parent / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key, value)


GOAL = "帮我推进 MoE 自推测解码论文的实验部分，告诉我还缺什么才能开始跑。"

SEGMENTS = [
    "基座就用 Qwen3-30B-A3B，这个定了，已经在 AutoDL 上能跑推理。",
    "草稿用前 4 层 expert 做 early-exit，这个方案定了。",
    "baseline 我还不确定跟谁比，可能跟自回归也可能跟 EAGLE。",
    "数据集还没想好，大概是中文长文本。",
    "单卡 A100-80G，这个确定。",
]


def main() -> int:
    _load_env()
    from cybercolleague.agent.chat import KimiChatModel
    from cybercolleague.context import ContextItem, ContextRole, ContextSource, IntakeDepth
    from cybercolleague.workflow import LiveSession, WorkflowSession
    from cybercolleague.workflow.information_checklist import ChecklistEngine

    model = KimiChatModel(timeout=90.0)
    if not model.api_key:
        print("SKIP: no LLM key configured (.env KIMI_API_KEY)")
        return 0

    session = WorkflowSession()
    live = LiveSession(
        session=session,
        chat_model=model,
        checklist_engine=ChecklistEngine(chat_model=model),
    )

    print("=== Stage 1: start task ===")
    checklist = live.start_task(GOAL)
    print(f"  建清单: {len(checklist.slots)} 个待收集项")
    assert checklist.slots, "checklist should not be empty"

    print("=== Stage 1: async ingest (non-blocking) ===")
    t = time.time()
    for seg in SEGMENTS:
        live.ingest_async(text=seg)
    submit_time = time.time() - t
    print(f"  {len(SEGMENTS)} 段提交耗时 {submit_time:.2f}s（应≈0），积压 {live.pending_intake()}")
    assert submit_time < 2.0, "submit should be non-blocking"

    print("=== Stage 1: drain backlog ===")
    drained = live.drain_intake(on_progress=lambda d, total: print(f"  消化 {d}/{total}"))
    assert drained, "drain should complete"
    assert live.pending_intake() == 0
    filled = [s.key for s in checklist.filled()]
    missing = [s.key for s in checklist.missing()]
    print(f"  已填 {len(filled)}: {filled}")
    print(f"  仍缺 {len(missing)}: {missing}")
    assert filled, "definite facts should have filled some slots"
    assert missing, "uncertain points should leave some slots empty"

    print("=== Stage 1: ask missing ===")
    questions = live.ask_missing()
    print(f"  追问 {len(questions)} 个:")
    for q in questions[:5]:
        print(f"    ? {q[:70]}")
    assert questions, "should ask about the empty slots"

    print("=== Stage 2: deep read a real material ===")
    session.context.add_item(
        ContextItem(
            source=ContextSource.CODE,
            role=ContextRole.REFERENCE,
            title="capabilities.py",
            uri_or_path="cybercolleague/capabilities.py",
            content="用户让我看的代码",
            depth=IntakeDepth.GLANCED,
        )
    )
    results = live.study_materials()
    print(f"  精读了 {len(results)} 份材料")
    for r in results:
        print(f"    📖 {r.title} (read_ok={r.read_ok}) 总结: {r.summary[:80]}")
        for q in r.questions[:2]:
            print(f"       ? {q[:70]}")
    assert results, "should have studied the added material"

    live.stop()
    print("\n=== SMOKE PASSED: stage-1 + stage-2 end-to-end ok ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
