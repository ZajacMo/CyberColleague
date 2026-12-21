"""Runtime setup diagnostics and built-in reproducible conflict-audit sample task."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from cybercolleague.agent import ChatMessage
from cybercolleague.context import (
    ContextEventActor,
    ContextEventType,
    ContextImportance,
    ContextItem,
    ContextRole,
    ContextSource,
    IntakeDepth,
)

from .brain import BrainMemoryLayer, BrainPhase, as_brain_session
from .checklist_models import InfoSlot, SlotSource, SlotStatus
from .information_checklist import InformationChecklist
from .state import TaskStatus


def runtime_diagnostics() -> dict[str, Any]:
    """Return secret-safe intake and voice configuration status for the desktop UI."""
    try:
        from cybercolleague.config import get_settings

        settings = get_settings()
    except Exception:  # noqa: BLE001
        settings = None

    provider = (
        (os.getenv("LLM_PROVIDER", "") or getattr(settings, "llm_provider", "kimi")).strip().lower()
    )
    if provider in {"groq", "openai"}:
        openai_key = (
            os.getenv("LLM_OPENAI_API_KEY", "")
            or getattr(settings, "llm_openai_api_key", "")
            or getattr(settings, "asr_api_key", "")
        ).strip()
        openai_url = (
            os.getenv("LLM_OPENAI_BASE_URL", "")
            or getattr(settings, "llm_openai_base_url", "")
            or getattr(settings, "asr_base_url", "")
        ).strip()
        openai_model = (
            os.getenv("LLM_OPENAI_MODEL", "")
            or getattr(settings, "llm_openai_model", "")
            or "qwen/qwen3.6-27b"
        ).strip()
        intake_configured = bool(openai_key and openai_url)
        intake_info = {
            "configured": intake_configured,
            "provider": provider,
            "model": openai_model if intake_configured else "",
            "base_url": openai_url,
        }
    else:
        kimi_key = (
            getattr(settings, "llm_api_key", "")
            or os.getenv("KIMI_API_KEY", "")
            or os.getenv("ANTHROPIC_API_KEY", "")
        ).strip()
        kimi_url = (
            os.getenv("LLM_BASE_URL", "")
            or os.getenv("ANTHROPIC_BASE_URL", "")
            or getattr(settings, "llm_base_url", "https://api.kimi.com/coding/v1")
        ).strip()
        kimi_model = (
            os.getenv("LLM_MODEL", "")
            or os.getenv("ANTHROPIC_MODEL", "")
            or getattr(settings, "llm_model", "kimi-for-coding")
        ).strip()
        intake_configured = bool(kimi_key)
        intake_info = {
            "configured": intake_configured,
            "provider": "kimi",
            "model": kimi_model if intake_configured else "",
            "base_url": kimi_url,
        }

    asr_provider = (
        (os.getenv("ASR_PROVIDER", "") or getattr(settings, "asr_provider", "openai"))
        .strip()
        .lower()
    )
    asr_key = (os.getenv("ASR_API_KEY", "") or getattr(settings, "asr_api_key", "")).strip()
    asr_url = (
        os.getenv("ASR_BASE_URL", "")
        or getattr(settings, "asr_base_url", "")
        or "https://api.openai.com/v1"
    ).strip()
    asr_model = (
        os.getenv("ASR_MODEL", "") or getattr(settings, "asr_model", "") or "whisper-1"
    ).strip()
    asr_configured = asr_provider != "none" and bool(asr_key)

    return {
        "intake_llm": intake_info,
        "voice_asr": {
            "configured": asr_configured,
            "provider": asr_provider,
            "model": asr_model if asr_configured else "",
            "base_url": asr_url,
        },
    }


def populate_sample_handoff(
    live: Any,
    *,
    locale: str = "zh",
    sample_dir: str = "",
) -> None:
    """Populate a realistic cross-document conflict audit scenario into the live session."""
    is_en = locale.strip().lower().startswith("en")
    live.reset_task()
    brain = as_brain_session(live.session)
    live.session = brain

    base_dir = (
        Path(sample_dir).expanduser()
        if sample_dir.strip()
        else Path("examples/conflict-audit-demo")
    )
    plan_uri = str(base_dir / "q4_launch_plan.md")
    quote_uri = str(base_dir / "vendor_quote_sheet.csv")

    if is_en:
        goal = "Cross-check Q4 AI Support launch plan against vendor quotes and deliver a verified sign-off audit"
        constraint_budget = "Q4 inference budget hard cap: <= CNY 120,000"
        constraint_latency = "Production response latency SLA: p95 <= 800 ms"
        deliverable_val = "Verified cost-vs-latency audit report (q4_cost_latency_audit.md)"
        plan_summary = (
            "Section 2 sets two non-negotiable launch gates: Q4 inference spend must not exceed "
            "CNY 120,000, and p95 latency must stay at or below 800 ms."
        )
        plan_excerpt = (
            'q4_launch_plan.md §2: "Hard Budget Cap: CNY 120,000 for Q4 total. '
            'Latency Redline: p95 <= 800 ms under peak ticket load."'
        )
        quote_summary = (
            "Conflict found across tiers: Standard Cluster fits budget (CNY 108,000) but breaches "
            "latency (p95 = 1,150 ms > 800 ms). Dedicated Enterprise meets latency (680 ms) but "
            "exceeds budget by CNY 38,400 (CNY 158,400). Row 3 proposes Hybrid Routing "
            "(CNY 118,500, p95 = 740 ms) if 70% FAQ traffic routing is approved."
        )
        quote_excerpt = (
            "vendor_quote_sheet.csv: Standard-Cluster=CNY 108,000 (1150 ms) | "
            "Dedicated-Enterprise=CNY 158,400 (680 ms) | Hybrid-Routing-Proposal=CNY 118,500 (740 ms)"
        )
        blocker_question = (
            "q4_launch_plan.md caps Q4 budget at CNY 120,000 with p95 <= 800 ms, which neither "
            "single-tier quote satisfies. Should I baseline the Hybrid Routing proposal "
            "(CNY 118,500 / 740 ms) or draft a CNY 38,400 budget-waiver audit for Dedicated Enterprise?"
        )
        user_turn = (
            "I opened our Q4 launch plan and the vendor quote sheet on screen. Please cross-check "
            "whether the quotes meet our budget and latency redlines, flag any mismatch, and write "
            "the sign-off audit report."
        )
        assistant_turn = (
            "I studied both files and found a direct conflict between the budget cap and SLA:\n"
            "• Standard Cluster (CNY 108,000) violates p95 <= 800 ms (measured 1,150 ms).\n"
            "• Dedicated Enterprise (680 ms) exceeds the CNY 120,000 cap by CNY 38,400.\n\n"
            f"One decision before I generate and verify the audit report:\n{blocker_question}"
        )
        completed_steps = [
            "Capture kickoff goal and hard launch gates from shared materials",
            "Deep-read q4_launch_plan.md and vendor_quote_sheet.csv to cross-check numbers",
        ]
        pending_steps = [
            "Confirm deployment tier trade-off with user",
            "Generate q4_cost_latency_audit.md and verify budget + latency arithmetic",
        ]
        fact_key = "conflict_detected"
        fact_val = (
            "Standard violates 800ms SLA (1150ms); Enterprise exceeds CNY 120k cap (CNY 158.4k)"
        )
        decision_note = "Sample kickoff loaded: waiting on 1 blocker trade-off before writing audit deliverable."
    else:
        goal = "核对 Q4 智能客服上线方案与供应商报价单的预算/延迟红线，输出经校验的立项核对报告"
        constraint_budget = "Q4 推理总预算硬上限：<= 120,000 元（不可超支）"
        constraint_latency = "线上响应延迟红线：高峰期 p95 <= 800 ms"
        deliverable_val = "带原文依据与算术核验的成本延迟核对报告 (q4_cost_latency_audit.md)"
        plan_summary = "方案第 2 节明确两条上线红线：Q4 推理总预算不超过 120,000 元，且高峰期响应延迟须满足 p95 <= 800 ms。"
        plan_excerpt = "q4_launch_plan.md §2：「Q4 推理总预算硬上限为 120,000 元；线上高峰期延迟红线 p95 <= 800 ms。」"
        quote_summary = (
            "交叉核对发现口径冲突：标准集群符合预算（108,000 元）但延迟超标（p95 = 1,150 ms > 800 ms）；"
            "独享企业版满足延迟（680 ms）但总价 158,400 元，超预算 38,400 元。报价单第 3 行给出了混合路由方案"
            "（118,500 元，p95 = 740 ms），需确认是否允许 70% 常见问答走量化节点。"
        )
        quote_excerpt = (
            "vendor_quote_sheet.csv：Standard-Cluster=108,000元 (1150ms) | "
            "Dedicated-Enterprise=158,400元 (680ms) | Hybrid-Routing-Proposal=118,500元 (740ms)"
        )
        blocker_question = (
            "《上线方案》要求预算 <= 120,000 元且 p95 <= 800 ms，单一标准版或独享版均无法同时满足。"
            "核对报告应按「混合路由方案（118,500 元 / 740 ms）」定稿，还是按「独享版并申请 38,400 元预算豁免」起草？"
        )
        user_turn = (
            "我把 Q4 上线方案和供应商刚发来的报价表都打开在屏幕上了，帮我核对一下报价能不能卡住预算和延迟红线，"
            "有矛盾先告诉我，没问题就出立项核对报告。"
        )
        assistant_turn = (
            "已深读两份材料，发现一处直接影响定稿的口径冲突：\n"
            "• 标准集群（108,000 元）延迟 p95 为 1,150 ms，违反 <= 800 ms 红线；\n"
            "• 独享企业版（680 ms）总价 158,400 元，超出预算上限 38,400 元。\n\n"
            f"在生成并校验报告前只需确认这 1 个决策点：\n{blocker_question}"
        )
        completed_steps = [
            "从共享屏幕材料提取立项核对目标与两条上线红线",
            "深读 q4_launch_plan.md 与 vendor_quote_sheet.csv 完成交叉比对",
        ]
        pending_steps = [
            "确认混合路由或预算豁免方案选择",
            "生成 q4_cost_latency_audit.md 并校验预算差额与 p95 指标",
        ]
        fact_key = "交叉核对结论"
        fact_val = "标准版延迟超标 350 ms；独享版超预算 38,400 元；混合路由两项达标"
        decision_note = "内置冲突核对样例已加载：仅追问 1 个改变交付走向的阻塞问题。"

    brain.work.set_goal(goal)
    brain.set_phase(BrainPhase.DEEP_RESEARCH)
    brain.work.transition(TaskStatus.WAITING_FOR_USER)
    brain.work.add_fact(fact_key, fact_val)
    brain.work.completed_steps = list(completed_steps)
    brain.work.replace_pending_steps(pending_steps)
    brain.work.add_question(blocker_question)

    live.checklist = InformationChecklist(
        goal=goal,
        slots=[
            InfoSlot(
                key="goal",
                description="Goal",
                status=SlotStatus.CONFIRMED,
                value=goal,
                sources=[SlotSource(text=user_turn, source_type="user_speech")],
            ),
            InfoSlot(
                key="constraint_budget",
                description="Budget constraint",
                status=SlotStatus.CONFIRMED,
                value=constraint_budget,
                sources=[SlotSource(text=plan_excerpt, source_type="document")],
            ),
            InfoSlot(
                key="constraint_latency",
                description="Latency SLA",
                status=SlotStatus.CONFIRMED,
                value=constraint_latency,
                sources=[SlotSource(text=plan_excerpt, source_type="document")],
            ),
            InfoSlot(
                key="deliverable",
                description="Deliverable",
                status=SlotStatus.CONFIRMED,
                value=deliverable_val,
                sources=[SlotSource(text=user_turn, source_type="user_speech")],
            ),
        ],
    )
    live._deep_questions = [blocker_question]
    live._intake_ready = True
    live._intake_confidence = 0.96

    doc_item = ContextItem(
        source=ContextSource.DOCUMENT,
        role=ContextRole.REFERENCE,
        title="q4_launch_plan.md",
        uri_or_path=plan_uri,
        content=plan_excerpt,
        importance=ContextImportance.HIGH,
        pinned=True,
        depth=IntakeDepth.STUDIED,
        metadata={
            "brain_phase": BrainPhase.DEEP_RESEARCH.value,
            "memory_layer": BrainMemoryLayer.CONTEXT.value,
            "deep_read_attempted": True,
            "deep_read_ok": True,
            "deep_analysis_ok": True,
            "deep_summary": plan_summary,
            "deep_evidence_excerpt": plan_excerpt,
            "sample_handoff": True,
        },
    )
    sheet_item = ContextItem(
        source=ContextSource.SPREADSHEET,
        role=ContextRole.REFERENCE,
        title="vendor_quote_sheet.csv",
        uri_or_path=quote_uri,
        content=quote_excerpt,
        importance=ContextImportance.HIGH,
        pinned=True,
        depth=IntakeDepth.STUDIED,
        metadata={
            "brain_phase": BrainPhase.DEEP_RESEARCH.value,
            "memory_layer": BrainMemoryLayer.CONTEXT.value,
            "deep_read_attempted": True,
            "deep_read_ok": True,
            "deep_analysis_ok": True,
            "deep_summary": quote_summary,
            "deep_evidence_excerpt": quote_excerpt,
            "sample_handoff": True,
        },
    )
    brain.context.add_item(doc_item)
    brain.context.add_item(sheet_item)
    brain.remember(
        decision_note,
        layer=BrainMemoryLayer.WORKING,
        phase=BrainPhase.DEEP_RESEARCH,
        title="Kickoff Readiness 96%" if is_en else "启动会就绪度 96%",
        role=ContextRole.IMPORTANT_NOTE,
        source=ContextSource.USER_SPEECH,
    )

    live.history = [
        ChatMessage(role="user", content=user_turn),
        ChatMessage(role="assistant", content=assistant_turn),
    ]


def resolve_sample_handoff(
    live: Any,
    *,
    choice: str = "hybrid",
    locale: str = "zh",
    output_dir: str = "",
) -> dict[str, Any]:
    """Apply the user's decision to the sample task, write the report, verify it, and deliver."""
    is_en = locale.strip().lower().startswith("en")
    use_hybrid = choice.strip().lower() != "waiver"
    brain = as_brain_session(live.session)
    live.session = brain

    for question in list(brain.work.open_questions):
        brain.work.resolve_question(question)
    live._deep_questions.clear()
    live._intake_questions.clear()

    if use_hybrid:
        selected_cost = 118_500
        selected_p95 = 740
        budget_delta = 120_000 - selected_cost
        user_answer = (
            "Go with the Hybrid Routing proposal (CNY 118,500 / 740 ms) and note the 70% FAQ routing gate."
            if is_en
            else "采用混合路由方案（118,500 元 / 740 ms），并在报告里注明 70% 常见问答走量化节点。"
        )
        decision_title = (
            "Selected Hybrid Routing (CNY 118,500, p95 740 ms)"
            if is_en
            else "已选定：混合路由方案（118,500 元，p95 740 ms）"
        )
    else:
        selected_cost = 158_400
        selected_p95 = 680
        budget_delta = 120_000 - selected_cost
        user_answer = (
            "Draft the Dedicated Enterprise option (CNY 158,400 / 680 ms) with an explicit CNY 38,400 budget waiver."
            if is_en
            else "按独享企业版（158,400 元 / 680 ms）定稿，在报告中明确列出 38,400 元预算豁免申请。"
        )
        decision_title = (
            "Selected Dedicated Enterprise + CNY 38,400 Waiver"
            if is_en
            else "已选定：独享企业版 + 38,400 元预算豁免"
        )

    target_root = (
        Path(output_dir).expanduser() if output_dir.strip() else Path("./data/sample-deliverables")
    )
    target_root.mkdir(parents=True, exist_ok=True)
    report_path = target_root / "q4_cost_latency_audit.md"

    if is_en:
        report_markdown = "\n".join(
            [
                "# Q4 AI Support Launch — Cost & Latency Sign-Off Audit",
                "",
                "## 1. Executive Decision",
                f"- **Approved Architecture**: {'Hybrid Routing Proposal' if use_hybrid else 'Dedicated Enterprise (with Budget Waiver)'}",
                f"- **Q4 Total Cost**: CNY {selected_cost:,} ({'CNY ' + f'{budget_delta:,} under' if budget_delta >= 0 else 'CNY ' + f'{abs(budget_delta):,} waiver above'} CNY 120,000 cap)",
                f"- **Measured Peak Latency**: p95 = {selected_p95} ms (passes <= 800 ms redline by {800 - selected_p95} ms)",
                "",
                "## 2. Cross-Checked Source Evidence",
                "| Tier | Q4 Total (CNY) | Budget Gate (<= 120,000) | Peak p95 (ms) | Latency Gate (<= 800 ms) | Verdict |",
                "| :--- | ---: | :--- | ---: | :--- | :--- |",
                "| Standard Cluster | 108,000 | PASS (-12,000) | 1,150 | FAIL (+350 ms) | Rejected |",
                f"| Dedicated Enterprise | 158,400 | {'WAIVER (+38,400)' if not use_hybrid else 'FAIL (+38,400)'} | 680 | PASS (-120 ms) | {'Selected w/ Waiver' if not use_hybrid else 'Over Budget'} |",
                f"| Hybrid Routing Proposal | 118,500 | PASS (-1,500) | 740 | PASS (-60 ms) | {'Selected Baseline' if use_hybrid else 'Alternative'} |",
                "",
                "## 3. Verification Receipt",
                "- Source A (`q4_launch_plan.md` §2) & Source B (`vendor_quote_sheet.csv` rows 1-3) reconciled.",
                "- Arithmetic & SLA checks verified after write.",
                "",
            ]
        )
    else:
        report_markdown = "\n".join(
            [
                "# Q4 智能客服试点上线 — 成本与延迟立项核对报告",
                "",
                "## 1. 定稿结论",
                f"- **选定部署方案**：{'混合路由方案（70% 常见问答量化节点 + 30% 复杂工单独享节点）' if use_hybrid else '独享企业版（附 38,400 元预算豁免申请）'}",
                f"- **Q4 总费用**：{selected_cost:,} 元（{'较 120,000 元红线结余 ' + f'{budget_delta:,} 元' if budget_delta >= 0 else '需专项豁免超支 ' + f'{abs(budget_delta):,} 元'}）",
                f"- **高峰期响应延迟**：p95 = {selected_p95} ms（优于 <= 800 ms 红线 {800 - selected_p95} ms）",
                "",
                "## 2. 原始材料交叉比对表",
                "| 报价档位 | Q4 总价 (元) | 预算红线 (<= 120,000) | 实测 p95 (ms) | 延迟红线 (<= 800 ms) | 核对结论 |",
                "| :--- | ---: | :--- | ---: | :--- | :--- |",
                "| Standard-Cluster | 108,000 | 达标 (-12,000) | 1,150 | 超标 (+350 ms) | 驳回 |",
                f"| Dedicated-Enterprise | 158,400 | {'申请豁免 (+38,400)' if not use_hybrid else '超支 (+38,400)'} | 680 | 达标 (-120 ms) | {'附豁免选定' if not use_hybrid else '未选'} |",
                f"| Hybrid-Routing-Proposal | 118,500 | 达标 (-1,500) | 740 | 达标 (-60 ms) | {'选定基线' if use_hybrid else '备选'} |",
                "",
                "## 3. 交付自检凭证",
                "- 已核对 `q4_launch_plan.md` 第 2 节与 `vendor_quote_sheet.csv` 全部 3 档报价数据一致性。",
                "- 预算差额与 p95 延迟余量算术核验通过。",
                "",
            ]
        )

    report_path.write_text(report_markdown, encoding="utf-8")
    written = report_path.read_text(encoding="utf-8")
    verified_ok = (
        f"{selected_cost:,}" in written
        and f"{selected_p95} ms" in written
        and selected_p95 <= 800
        and (selected_cost <= 120_000 if use_hybrid else abs(budget_delta) == 38_400)
    )
    if not verified_ok:
        raise RuntimeError("Sample deliverable verification failed post-write check.")

    brain.set_phase(BrainPhase.EXECUTION)
    brain.remember(
        user_answer,
        layer=BrainMemoryLayer.WORKING,
        phase=BrainPhase.EXECUTION,
        title=decision_title,
        role=ContextRole.DECISION,
        source=ContextSource.USER_TEXT,
    )
    verification_summary = (
        f"Verified {report_path.name} ({len(written)} chars): p95={selected_p95}ms <= 800ms, "
        f"Q4 total=CNY {selected_cost:,}."
        if is_en
        else f"已校验本地交付物 {report_path.name}（{len(written)} 字符）：p95={selected_p95} ms <= 800 ms，"
        f"Q4 总价={selected_cost:,} 元，所有表格算术一致。"
    )
    brain.events.record(
        ContextEventType.TOOL_RESULT_RECORDED,
        f"Wrote {report_path}",
        actor=ContextEventActor.TOOL,
        source=ContextSource.FILE,
        importance=ContextImportance.HIGH,
        resource_uri=str(report_path),
    )
    brain.events.record(
        ContextEventType.VERIFICATION_RECORDED,
        verification_summary,
        actor=ContextEventActor.ASSISTANT,
        source=ContextSource.FILE,
        importance=ContextImportance.HIGH,
        payload={"success": True, "artifact_path": str(report_path)},
    )
    brain.remember(
        f"{verification_summary}\nPath: {report_path}",
        layer=BrainMemoryLayer.EXECUTION,
        phase=BrainPhase.EXECUTION,
        title=f"Verified Deliverable: {report_path.name}"
        if is_en
        else f"已验证交付物：{report_path.name}",
        role=ContextRole.IMPORTANT_NOTE,
        source=ContextSource.FILE,
        metadata={"execution_kind": "verification", "artifact_path": str(report_path)},
    )

    done_steps = list(brain.work.completed_steps) + list(brain.work.pending_steps)
    brain.work.completed_steps = done_steps
    brain.work.replace_pending_steps([])
    brain.work.transition(TaskStatus.DELIVERED)

    delivery_reply = (
        f"Audit report generated and verified: `{report_path}`\n"
        f"• Selected tier: {'Hybrid Routing (CNY 118,500 / p95 740 ms)' if use_hybrid else 'Dedicated Enterprise (CNY 158,400 / p95 680 ms, CNY 38,400 waiver)'}\n"
        "• Post-write verification passed (3/3 source rows reconciled, SLA & budget delta checked)."
        if is_en
        else f"立项核对报告已生成并通过自检：`{report_path}`\n"
        f"• 定稿方案：{'混合路由方案（118,500 元 / p95 740 ms，较预算上限结余 1,500 元）' if use_hybrid else '独享企业版（158,400 元 / p95 680 ms，附 38,400 元预算豁免明细）'}\n"
        "• 写入后校验已通过（3 档报价交叉核对一致，预算余量与延迟红线均已复算）。"
    )
    live.history.append(ChatMessage(role="user", content=user_answer))
    live.history.append(ChatMessage(role="assistant", content=delivery_reply))
    return {
        "artifact_path": str(report_path),
        "verified": True,
        "reply": delivery_reply,
    }
