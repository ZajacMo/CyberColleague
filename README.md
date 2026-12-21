<div align="center">

<img src="docs/assets/cybercolleague-icon.svg" width="84" height="84" alt="CyberColleague icon" />

# CyberColleague

**Brief it like a real colleague. Get back verified, finished work.**

Share your screen and talk through your files in English or Chinese—CyberColleague reads every source in full, asks only when a real decision changes the outcome, completes the work locally, and verifies its own output before delivery.

[![Download Latest Release](https://img.shields.io/github/v/release/ZajacMo/CyberColleague?include_prereleases&label=download&logo=github&style=flat-square&color=1f4b45)](https://github.com/ZajacMo/CyberColleague/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/ZajacMo/CyberColleague/ci.yml?branch=master&label=ci&style=flat-square)](https://github.com/ZajacMo/CyberColleague/actions/workflows/ci.yml)
[![Live Showcase](https://img.shields.io/badge/Live_Showcase-github.io-265c53?style=flat-square&logo=githubpages&logoColor=white)](https://zajacmo.github.io/CyberColleague/)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows-2f4858?style=flat-square)](https://github.com/ZajacMo/CyberColleague/releases/latest)
[![License](https://img.shields.io/badge/License-AGPL--3.0-e6a85c?style=flat-square)](LICENSE)

[**Download App (Windows & macOS)**](https://github.com/ZajacMo/CyberColleague/releases/latest) · [Live Interactive Demo](https://zajacmo.github.io/CyberColleague/) · [What It Delivers](#what-lands-on-your-desk) · [2-Minute Sample](#try-it-in-2-minutes) · [Architecture](#for-developers--architecture) · [Contributing](CONTRIBUTING.md) · [**简体中文**](README.zh-CN.md)

<br />

<img src="docs/assets/live-workbench-demo.gif" alt="Real running CyberColleague desktop workbench: 1-key quick setup, cross-document conflict caught with source excerpts, single decision click, and post-write verified local deliverable." width="100%" />

</div>

---

Most AI tools still treat you like a context courier: take screenshots, copy-paste excerpts, write a 500-word prompt, answer ten filler questions, and double-check whether the confident output actually matches your files.

**CyberColleague** replaces prompt engineering with a natural 2-minute briefing. Open your PDFs, spreadsheets, code, or browser tabs, click **Start New Task**, and talk through what you need. Everything complex stays invisible backstage—what lands back on your desk is a checked, traceable local deliverable.

## What Lands on Your Desk

| Scenario | What You Show & Say | What CyberColleague Delivers | Why It Saves Rework |
| :--- | :--- | :--- | :--- |
| **1. Spec vs. Quote Conflict Audit** ([Sample included](examples/conflict-audit-demo/README.md)) | Open a launch plan and vendor quote table on screen; ask whether the quotes meet your redlines. | A verified sign-off report (`q4_cost_latency_audit.md`) reconciling every tier, flagging contradictions upfront, and checking all budget/SLA arithmetic. | Catches hidden cross-file contradictions *before* drafting—and asks only 1 trade-off decision instead of a 10-field form. |
| **2. Research Logs & Benchmark Report** | Flip through a reference paper PDF, raw experiment CSVs, and an evaluation script while explaining the comparison you need. | Fixed, runnable evaluation script + regenerated charts + a report where every metric points back to the exact log and page. | Never fabricates numbers—and honestly separates a page *glanced on screen* from a file *read in full*. |
| **3. Multi-Page Spec to Working Code** | Scroll through a 12-page specification PDF and starter repo while stating your constraints. | Tested local implementation + verification log checked rule-by-rule against mandatory criteria. | Reads the entire document before acting so constraints buried on page 8 never force a rewrite. |

## How It Differs

| What You Care About | Typical Chatbots | Black-Box Agents | **CyberColleague** |
| :--- | :--- | :--- | :--- |
| **Handing off messy work** | Screenshot, paste, and summarize everything yourself | Write a rigid specification prompt upfront | **Share your screen and talk through your files naturally** |
| **Reading long docs & repos** | Skims snippets; often treats 1 screenshot as the whole file | Opaque—hard to tell what was actually read | **Reads full files and labels *glanced* vs. *studied* honestly** |
| **Ambiguity & contradictions** | Either guesses blindly or dumps a questionnaire | Makes silent assumptions that break later | **0 questions when clear; 1–3 evidence-backed decisions when blocked** |
| **Delivery standard** | Polished advice you still have to assemble and test | Claims “done” without verifying outputs | **Checks files and numbers after writing—reworks automatically if checks fail** |
| **Safety boundaries** | Safe only because it cannot touch your folder | Broad shell access guarded by soft instructions | **Autonomous inside task workspace; hard approval gate for deletes, pushes, or sends** |
| **Multi-day continuity** | Fragmented chat threads that lose rules | Resets once a single run finishes | **Persists goals, rules, sources, and verified progress across restarts** |

## Six Habits of a Dependable Colleague

- **Show & Talk Briefing** — Flip across documents, spreadsheets, and code at your normal speaking pace in English or Chinese (camera is never requested). Each spoken thought stays linked to what was visible on screen at that moment.
- **Honest Reading** — Seeing page 3 on your display is recorded as *"saw p.3 only"* until the full file is studied in the background. Every finding lets you expand the exact quoted excerpt.
- **Zero Filler Questionnaires** — Simple, reversible tasks begin right away. When two files contradict each other, CyberColleague quotes both sources and asks only the single decision that changes execution.
- **1-Key Quick Setup & Pinned Execution Model** — Paste **one** Groq or OpenAI-compatible key inside the workbench to light up both screen understanding and bilingual Whisper voice immediately (no `.env` file editing). Your chosen execution model stays visibly pinned and never silently drifts to another provider.
- **Hard Workspace Boundaries** — Local drafting and checks run without nagging; deleting files, running `git push`, deploying, sending external requests, or touching credentials always pauses for your explicit click.
- **Self-Verified Delivery** — Results cannot enter the delivered state until post-write verification succeeds.

## Try It in 2 Minutes

### Option 1 — Download Desktop Installer (Recommended)

1. Download the latest installer from [**GitHub Releases**](https://github.com/ZajacMo/CyberColleague/releases/latest):
   - **Windows (x64)**: `CyberColleague-0.2.0-x64-setup.exe` (or portable `.exe`)
   - **macOS (Apple Silicon)**: `CyberColleague-0.2.0-arm64.dmg`
2. **Instant Zero-Key Walkthrough**: Open CyberColleague and click **Try Conflict-Audit Sample** on the workbench. Inspect the cross-document budget/latency conflict caught between [`q4_launch_plan.md`](examples/conflict-audit-demo/q4_launch_plan.md) and [`vendor_quote_sheet.csv`](examples/conflict-audit-demo/vendor_quote_sheet.csv), pick one trade-off, and open the locally generated & verified `q4_cost_latency_audit.md`.
3. **Go Live in 30 Seconds**: Click **Quick Setup** at the top of the workbench, paste **1 API key** (e.g., Groq or OpenAI for simultaneous vision intake + Whisper speech), pick your execution model in **Model Services**, and click **Start New Task**.

### Option 2 — Build & Run from Source

Prerequisites: **Python 3.10+** with [`uv`](https://docs.astral.sh/uv/) and **Node.js 22+** with `corepack`.

```bash
# 1. Python intake & workflow core
uv sync --extra dev --extra voice
uv run pytest -q

# 2. Electron desktop workbench
cd stage3-app
cp -n .env.example .env || true
corepack pnpm install --frozen-lockfile
corepack pnpm packages:build
corepack pnpm dev
```

<details>
<summary><strong>Package native desktop installers locally</strong></summary>

```bash
cd stage3-app
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

</details>

## For Developers & Architecture

<p align="center">
  <img src="docs/assets/architecture-flow.svg" alt="CyberColleague three-tier architecture: Live Multimodal Perception, Async Python JSON-RPC Bridge with BrainSession, and Managed Desktop Executor with Hard Tool Boundary Guard." width="100%" />
</p>

<details>
<summary><strong>Expand repository structure &amp; engineering design</strong></summary>

```text
CyberColleague/
├── cybercolleague/          # Focused Python core (~90 files): intake, readiness, deep reading & JSON-RPC bridge
│   ├── agent/               # Multimodal chat adapters & steerable execution handles
│   ├── context/             # Display frames, Win32/macOS window semantics, OCR & material readers
│   ├── memory/              # Chunked background consolidation & layered stores
│   ├── voice/               # Recording, VAD & Whisper / Doubao speech adapters
│   └── workflow/            # BrainSession, 95% readiness checklist, consequential gate & sample handoff
├── stage3-app/              # Electron 41 + React 19 + TypeScript desktop workbench
│   ├── src/main/            # CyberColleagueService, pinned ManagedExecutor & executionBoundaryGuard.ts
│   ├── src/renderer/        # Quiet light-first 3-stage workbench, 1-key quick setup & approval prompts
│   └── src/shared/          # Typed IPC channels & schemas
├── examples/                # Reproducible sample handoffs (conflict-audit-demo)
├── website/                 # Zero-build interactive bilingual GitHub Pages showcase
├── docs/                    # Product workflow, architecture specs, roadmap & visual assets
├── CONTRIBUTING.md          # Fast onboarding guide for contributors
└── SECURITY.md              # Local-first privacy & execution boundary policy
```

Key engineering invariants:
- **Async Multiplexed Bridge (`cybercolleague/bridge.py`)**: Stdlib-only cold start (`python -S` verified), non-blocking read paths (`project_overview`, `runtime_status`, `intake_status`), per-session write locks, and hot-reloadable `runtime.env`.
- **Unified Task State (`BrainSession`)**: `quick_intake`, `deep_research`, and `execution` mutate one persisted state store rather than passing lossy one-shot summary prompts.
- **Deterministic Boundary Interception (`executionBoundaryGuard.ts`)**: Enforced at `PreToolUse` / `canUseTool` before any shell, filesystem, or network tool executes.

</details>

## Documentation & Community

| Resource | Purpose |
| :--- | :--- |
| [Live Showcase (`github.io`)](https://zajacmo.github.io/CyberColleague/) | Interactive 3-stage browser preview in English & Chinese |
| [Built-in Conflict-Audit Sample](examples/conflict-audit-demo/README.md) | 2-minute reproducible cross-document audit walkthrough |
| [PRODUCT.md](PRODUCT.md) & [DESIGN.md](DESIGN.md) | Product principles, anti-questionnaire rules, and visual design system |
| [docs/LIVE_KICKOFF_WORKFLOW.md](docs/LIVE_KICKOFF_WORKFLOW.md) | Kickoff state machine, 95% readiness formula, and colleague etiquette |
| [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) | Electron / IPC / Python bridge boundaries, permissions, and signing |
| [CONTRIBUTING.md](CONTRIBUTING.md) & [SECURITY.md](SECURITY.md) | Contributor map, local checks, and security disclosure policy |

## License & Upstream Notice

CyberColleague is open-source software licensed under [AGPL-3.0](LICENSE). The desktop shell was originally forked from Cherry Studio with all required third-party notices preserved in [LICENSE](LICENSE). Inherited upstream telemetry is disabled by default (`upstreamBoundary.ts`), generic chat-client clutter is removed from the product navigation, and all CyberColleague workflows, UI, branding, and releases are independently maintained.
