<div align="center">

<img src="docs/assets/cybercolleague-icon.svg" width="84" height="84" alt="CyberColleague icon" />

# CyberColleague

**An open-source desktop AI colleague that watches your shared screen, listens in Chinese & English, clarifies only what blocks work, executes across tools, and verifies before delivery.**

[![Live Showcase](https://img.shields.io/badge/Live_Showcase-github.io-1f4b45?style=flat-square&logo=githubpages&logoColor=white)](https://zajacmo.github.io/CyberColleague/)
[![Pages Deploy](https://img.shields.io/github/actions/workflow/status/ZajacMo/CyberColleague/pages.yml?branch=master&label=pages&style=flat-square)](https://github.com/ZajacMo/CyberColleague/actions/workflows/pages.yml)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows-2f4858?style=flat-square)](docs/DESKTOP_ARCHITECTURE.md)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](pyproject.toml)
[![Electron](https://img.shields.io/badge/Electron-41-47848f?style=flat-square&logo=electron&logoColor=white)](stage3-app/package.json)
[![License](https://img.shields.io/badge/License-AGPL--3.0-e6a85c?style=flat-square)](LICENSE)

[Live Showcase](https://zajacmo.github.io/CyberColleague/) · [Why CyberColleague](#why-cybercolleague) · [Capabilities](#key-capabilities) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Documentation](#documentation) · [简体中文](README.zh-CN.md)

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-workbench-dark.svg" />
  <img src="docs/assets/hero-workbench-light.svg" alt="CyberColleague desktop workbench preview showing three-stage navigation, Shared Task Brain sidebar, hard execution boundary approval card, and floating screen and voice intake panel." width="100%" />
</picture>

</div>

---

Most AI tools still force humans to act as context couriers: screenshot, transcribe, paste, write a long prompt, clarify in five chat turns, and hope the output is actually right.

**CyberColleague** turns a natural project kickoff into verified, end-to-end work. Click **Start Intake** once, flip through PDFs, code, and browser tabs while explaining what you need in English or Chinese, and let one continuous **Shared Task Brain** carry the work from understanding → deep research → execution → verification → delivery—with zero manual Agent configuration.

## Why CyberColleague?

| Dimension | Typical Chat Shells | One-Shot Agents | **CyberColleague** |
| :--- | :--- | :--- | :--- |
| **Context Handoff** | Copy, paste, and re-explain background | Write a detailed upfront prompt | Share your screen and talk naturally |
| **Ambiguity & Follow-ups** | Either guesses blindly or dumps questionnaires | Proceeds with hidden assumptions | 0 questions on simple tasks; 1–3 grounded blockers on complex ones |
| **Perception Honesty** | Often treats a screenshot like a full file | Opacity during browsing/execution | Strictly distinguishes *glanced*, *transcribed*, *studied*, and *verified* |
| **Cross-Phase Continuity** | Fragmented prompts across sessions | Resets once a task finishes | One persisted `BrainSession` survives restarts and phase transitions |
| **Safety Boundary** | Advice only or ad-hoc prompts | Broad shell access behind soft instructions | Hard `PreToolUse` / `canUseTool` guard pauses on destructive, external, or secret ops |
| **Delivery Standard** | Confident text output | Reports completion without checking | Mandatory verification gate before entering `DELIVERED` |

## Key Capabilities

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Time-Aligned Screen &amp; Voice Intake</h3>
      One toggle starts full-display capture and microphone listening (camera is never requested). Silero VAD segments natural pauses, supports Faster-Whisper / Groq / OpenAI-compatible STT plus optional Doubao realtime speech, and binds every utterance to its contemporaneous <code>capture_id</code>.
    </td>
    <td width="50%" valign="top">
      <h3>Anti-Questionnaire 95% Readiness Gate</h3>
      An internal dynamic checklist scores task readiness without exposing form clutter. Simple, reversible tasks start immediately. Complex tasks run two restrained clarification rounds anchored by quoted user evidence—and never auto-approve consequential risk when offline.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Shared Task Brain (<code>BrainSession</code>)</h3>
      <code>quick_intake</code>, <code>deep_research</code>, and <code>execution</code> share one persisted state store covering goals, constraints, sources, decisions, verification evidence, and layered memory (working, context, research, execution, long-term). New tasks isolate cleanly; interrupted tasks resume by ID.
    </td>
    <td width="50%" valign="top">
      <h3>macOS &amp; Win32 Semantic Awareness</h3>
      Beyond frame diffs and native OCR, <code>DesktopObserver</code> extracts active application names, window titles, file paths, and document page numbers across macOS accessibility and Windows Win32 APIs, emitting structured <code>FILE_OPENED</code> and <code>PAGE_CHANGED</code> events.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Hard Execution Boundary Guard</h3>
      <code>executionBoundaryGuard.ts</code> intercepts tool calls before execution—not just via system prompts. Workspace writes and safe local checks proceed automatically, while recursive deletes, <code>git push</code>, deploys, outbound POSTs, global installs, and credential/out-of-workspace writes pause for explicit approval.
    </td>
    <td width="50%" valign="top">
      <h3>Async Multiplexed Python Bridge</h3>
      <code>cybercolleague/bridge.py</code> runs an <code>asyncio</code> multiplexed JSON-RPC loop over stdio with non-blocking read paths (<code>project_overview</code>, <code>intake_status</code>, <code>brain_handoff</code>), per-session write serialization, deferred background memory consolidation, and stdlib-only cold startup.
    </td>
  </tr>
</table>

> **Runtime Note:** Stage 3 uses the Claude Agent SDK strictly as its tool-loop runtime while calling the model configured in the app's dedicated execution profile—for example, `deepseek:deepseek-v4-flash` calls the DeepSeek endpoint, not Anthropic Claude models.

## How It Works

1. **Start Intake** — One button requests screen and microphone permission (never camera) and opens a compact floating status panel.
2. **Show &amp; Explain** — Open PDFs, repos, spreadsheets, or webpages while speaking English or Chinese. Natural pauses segment speech and link each turn to the visible frame.
3. **Minimal Clarification** — Stop intake. Clear, reversible tasks begin immediately; ambiguous or high-risk tasks ask only the concrete blockers that change execution.
4. **Deep Research** — The colleague reads full materials, cross-checks evidence, flags conflicts with excerpts, and surfaces 1–3 decision questions only if needed.
5. **Managed Execution** — With readiness ≥ 95% and no open authorization gates, the internal executor plans and runs tools inside an isolated task workspace.
6. **Verify &amp; Deliver** — Results must pass verification after the latest tool action before delivery. Failed checks loop back to diagnose and retry—never silently pretending work is done.

## Architecture

<p align="center">
  <img src="docs/assets/architecture-flow.svg" alt="CyberColleague three-tier architecture: Live Multimodal Perception, Async Python JSON-RPC Bridge with BrainSession, and Managed Desktop Executor with Hard Tool Boundary Guard." width="100%" />
</p>

```text
CyberColleague/
├── cybercolleague/          # Bundled Python intake, perception & workflow bridge
│   ├── agent/               # Model adapters & steerable execution handles
│   ├── context/             # Screen, Win32/macOS window semantics, OCR & materials
│   ├── memory/              # Chunked consolidation & layered stores
│   ├── voice/               # Recording, VAD & STT adapters
│   └── workflow/            # BrainSession, checklist models, consequential gate & guardrails
├── stage3-app/              # Electron 41 + React 19 + TypeScript desktop app
│   ├── src/main/            # Main process, ManagedExecutor, boundary guard, MCP & data layer
│   ├── src/renderer/        # Quiet light-first three-stage workbench UI
│   ├── src/shared/          # IPC channels, schemas & shared types
│   └── packages/            # Workspace packages referenced by the app
├── website/                 # Zero-build interactive bilingual GitHub Pages showcase
├── docs/                    # Architecture specs, kickoff workflow, roadmap & SVG assets
├── scripts/                 # Standalone Python bridge packaging scripts
├── PRODUCT.md               # Product principles & accessibility targets
└── DESIGN.md                # Design tokens & layout constraints
```

Local runtime state (`data/`, `.env`, captures, task memory, test artifacts, and build outputs) stays strictly on your machine and never enters Git.

## Quick Start

### Python Bridge

```bash
uv sync --extra dev --extra voice
uv run pytest
uv run ruff check cybercolleague scripts
uv run ruff format --check cybercolleague scripts
```

See [`.env.example`](.env.example) for model and speech provider variables (including optional `CYBERCOLLEAGUE_DOUBAO_API_KEY` for Doubao Seeduplex realtime intake). In desktop usage, providers are configured through app settings and stored locally.

### Desktop App

```bash
cd stage3-app
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

Build &amp; verify:

```bash
corepack pnpm typecheck
corepack pnpm build:check
corepack pnpm build
```

Package native runtime for the current platform:

```bash
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

## Documentation

| Document | Focus |
| :--- | :--- |
| [Live Showcase (`github.io`)](https://zajacmo.github.io/CyberColleague/) | Interactive three-stage workbench preview and bilingual landing page |
| [PRODUCT.md](PRODUCT.md) | Target users, product principles, anti-references, and WCAG 2.1 AA targets |
| [DESIGN.md](DESIGN.md) | Visual tokens, quiet light-first layout rules, motion, and accessibility |
| [docs/LIVE_KICKOFF_WORKFLOW.md](docs/LIVE_KICKOFF_WORKFLOW.md) | Kickoff state machine, 95% readiness formula, and colleague behavior rules |
| [docs/BRAIN_SESSION_ARCHITECTURE.md](docs/BRAIN_SESSION_ARCHITECTURE.md) | Shared task brain state schema and invariants |
| [docs/DESKTOP_ARCHITECTURE.md](docs/DESKTOP_ARCHITECTURE.md) | Electron / IPC / Python bridge boundaries, permissions, and signing |
| [docs/ROADMAP.md](docs/ROADMAP.md) | v1 beta bar, next milestones, and explicit non-goals |
| [docs/DEVELOPMENT_HANDOFF.md](docs/DEVELOPMENT_HANDOFF.md) | Engineering handoff notes and verified test/build baselines |

## Open Source &amp; Upstream

CyberColleague is released under the [AGPL-3.0 License](LICENSE). The desktop shell was originally forked from Cherry Studio and retains all required third-party notices in [LICENSE](LICENSE). Upstream telemetry is disabled by default (`upstreamBoundary.ts`), generic upstream agent configuration surfaces are hidden, and all product UI, workflows, branding, and releases belong to CyberColleague.
