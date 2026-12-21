# Built-in Sample Handoff: Cross-Document Conflict Audit

This folder contains a 2-minute reproducible task demonstrating why **CyberColleague** is different from a chat box or a blind one-shot agent.

## The Scenario

You have two files open on your desktop before a sign-off meeting:

1. [`q4_launch_plan.md`](q4_launch_plan.md) — Product launch plan setting two hard gates:
   - **Q4 Total Budget Cap**: `<= CNY 120,000`
   - **Peak Response Latency**: `p95 <= 800 ms`
2. [`vendor_quote_sheet.csv`](vendor_quote_sheet.csv) — Three vendor deployment quotes:
   - `Standard-Cluster`: `CNY 108,000` / `1,150 ms` (breaks latency SLA)
   - `Dedicated-Enterprise`: `CNY 158,400` / `680 ms` (breaks budget cap by `CNY 38,400`)
   - `Hybrid-Routing-Proposal`: `CNY 118,500` / `740 ms` (meets both if 70% FAQ routing is approved)

## Two Ways to Try It

### Option A — 1-Click Inside the App (Zero API Key Required)
1. Open **CyberColleague**.
2. Click **Try Conflict-Audit Sample** (`体验冲突核对样例`) on the workbench.
3. Inspect Stage 2 (**Deep Research**) to see the quoted cross-document conflict and the **single decision blocker**.
4. Click either trade-off button to generate and post-verify `q4_cost_latency_audit.md` locally.

### Option B — Live Screen & Voice Kickoff
1. Configure one multimodal key in **Quick Setup** (e.g., Groq or OpenAI) and select an execution model.
2. Open `q4_launch_plan.md` and `vendor_quote_sheet.csv` side by side on your display.
3. Click **Start New Task** (`开始新任务`), share your screen, and say:
   > *"Check whether the vendor quote sheet meets the budget and latency redlines in our Q4 launch plan, tell me if anything conflicts, and write the sign-off audit report."*
4. Stop intake, answer the 1 conflict decision by voice or text, and inspect the verified report delivered in Stage 3.
