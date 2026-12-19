# CyberColleague

English | [简体中文](README.zh-CN.md)

CyberColleague is an open-source desktop AI colleague. Once explicitly enabled by the user, it observes the shared display, continuously listens to Chinese and English spoken context, consolidates scattered speech and screen material into a single task context, and then researches, executes, verifies, and delivers the result.

It is not a chat shell that forces users to configure agents manually. Multi-agent orchestration, memory, model routing, tool calling, and task execution run backstage; the user interacts through one task conversation and a single Start/Stop intake entry point.

## Current Capabilities

- macOS and Windows Electron desktop application with a standalone brand shell.
- One-click screen and microphone intake; camera access is never requested.
- VAD segmentation, Groq/OpenAI-compatible Whisper bilingual transcription, and optional Doubao realtime voice intake.
- Screen snapshots, OCR, macOS/Windows foreground window semantic observation, material reading, and multimodal model inputs.
- Async multiplexed Python JSON-RPC bridge with non-blocking read paths and per-session write serialization.
- Dynamic information checklist, readiness assessment, minimal blocking follow-up questions, and a shared task brain.
- Tool execution via an internal agent runtime using configured models such as DeepSeek.
- Hard tool execution boundary gates, explicit approval prompts, verification, recovery, and persisted sessions.

Stage 3 uses the Claude Agent SDK as its tool-loop runtime, while the actual model comes from the app's dedicated execution model configuration—for example, `deepseek:deepseek-v4-flash` calls the DeepSeek endpoint rather than Anthropic Claude models.

## Repository Structure

```text
CyberColleague/
├── cybercolleague/          # Python intake/workflow bridge bundled into the desktop app
│   ├── agent/               # Model adapters and execution steering
│   ├── context/             # Screen, window semantics, OCR, materials, and evidence events
│   ├── memory/              # Project memory and consolidation
│   ├── voice/               # Recording, VAD, and STT
│   └── workflow/            # Intake, clarification, research, readiness, and task state
├── stage3-app/              # Electron + React + TypeScript desktop application
│   ├── src/main/            # Main process, managed executor, boundary guard, MCP, and data layer
│   ├── src/renderer/        # Product UI
│   ├── src/shared/          # IPC channels, schemas, and shared types
│   └── packages/            # Workspace packages referenced by the app
├── scripts/                 # Python bridge packaging scripts
├── docs/                    # Architecture, kickoff workflow, and roadmap
├── PRODUCT.md               # Product principles
└── DESIGN.md                # Product-level design constraints
```

`data/`, `.env`, screenshots, task memory, test materials, and build outputs are local runtime artifacts and are excluded from GitHub.

## Local Development

### Python bridge

```bash
uv sync --extra dev --extra voice
uv run pytest
uv run ruff check cybercolleague scripts
uv run ruff format --check cybercolleague scripts
```

See [`.env.example`](.env.example) for model and voice configuration. During normal desktop use, model providers are managed through app settings and the local database rather than committed secrets.

### Desktop app

```bash
cd stage3-app
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

Full quality checks:

```bash
corepack pnpm build:check
corepack pnpm build
```

Package for the current platform:

```bash
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

## Core Workflow

1. The user clicks **Start intake**.
2. The app captures the selected full display and listens to the microphone.
3. Each natural pause produces a speech segment; the background pipeline processes previous segments while listening to the next.
4. When intake stops, the colleague asks only the few questions that genuinely block execution; simple, reversible tasks with a clear deliverable start immediately.
5. The internal executor reads the same shared task brain to research materials, call tools, verify outcomes, and write progress back.
6. Paid, external, privacy-sensitive, destructive, or irreversible actions require explicit user authorization.

See [Desktop Architecture](docs/DESKTOP_ARCHITECTURE.md), [Live Kickoff Workflow](docs/LIVE_KICKOFF_WORKFLOW.md), and [Roadmap](docs/ROADMAP.md) for details.

## Open Source & Upstream

CyberColleague is an independent product. The desktop shell was originally forked from Cherry Studio, and all required third-party notices remain in [LICENSE](LICENSE). The UI, task workflow, branding, and releases belong to CyberColleague. Upstream code serves purely as an engineering foundation—users do not need Cherry Studio installed, and generic agent configuration surfaces are not exposed.
