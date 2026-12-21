# Contributing to CyberColleague

Thank you for your interest in contributing to **CyberColleague**! Our goal is to turn natural screen-and-voice project handoffs into verified, end-to-end deliverables—without forcing users to write 500-word prompts or manually wire up agent graphs.

---

## Where the Code Lives (Don't Be Intimidated by Repo Size)

Although the repository contains ~4,300 files because `stage3-app/` builds on an Electron desktop shell originally forked from Cherry Studio, **95% of CyberColleague's core product logic lives in ~130 focused files**:

| Area | Directory / Entry Points | Role |
| :--- | :--- | :--- |
| **Python Core & Shared Task Brain** (~90 files) | `cybercolleague/` (`workflow/`, `context/`, `voice/`, `memory/`, `bridge.py`) | Live screen & voice intake, 95% readiness gate, deep material reading, conflict detection, and JSON-RPC bridge |
| **Desktop Colleague Workbench UI** | `stage3-app/src/renderer/pages/cybercolleague/` & `stage3-app/src/renderer/pages/settings/CyberColleague*.tsx` | Quiet light-first 3-stage workbench, 1-key quick setup, voice/screen meeting bar, and approval cards |
| **Managed Executor & Hard Safety Guard** | `stage3-app/src/main/services/CyberColleagueService.ts` & `stage3-app/src/main/services/cybercolleague/` | Lifecycle management, dedicated execution model pinning, `executionBoundaryGuard.ts`, and upstream isolation |
| **Reproducible Sample Task** | `examples/conflict-audit-demo/` | Built-in cross-document conflict audit showcase |
| **Interactive Web Showcase** | `website/` | Zero-build bilingual (`EN` / `中文`) GitHub Pages preview |

Before changing product behavior, please skim:
- [`PRODUCT.md`](PRODUCT.md) — Target users, product principles, and anti-questionnaire rules
- [`DESIGN.md`](DESIGN.md) — Quiet light-first visual system and accessibility guidelines
- [`docs/LIVE_KICKOFF_WORKFLOW.md`](docs/LIVE_KICKOFF_WORKFLOW.md) — Kickoff state machine and colleague etiquette

---

## Local Development Setup

### Prerequisites
- **Python 3.10+** with [`uv`](https://docs.astral.sh/uv/)
- **Node.js 22+** with `corepack` enabled (`corepack enable`)

### 1. Python Core & Bridge
Working strictly on intake, readiness scoring, material reading, or window semantics? You don't even need to launch Electron:

```bash
uv sync --extra dev --extra voice
uv run pytest -q
uv run ruff check cybercolleague scripts
uv run ruff format --check cybercolleague scripts
```

> **Cold-Start Rule:** Keep top-level imports in `cybercolleague/bridge.py` (and modules imported during `BridgeSession()` init) compatible with Python's standard library (`python -S`), deferring third-party imports like `pydantic` until request execution. `test_lightweight_bridge_runtime.py` enforces this automatically.

### 2. Desktop Workbench (`stage3-app`)

```bash
cd stage3-app
cp -n .env.example .env || true
corepack pnpm install --frozen-lockfile
corepack pnpm packages:build
corepack pnpm dev
```

Run CyberColleague's desktop checks before opening a PR:

```bash
cd stage3-app
corepack pnpm i18n:check
corepack pnpm docs:check-links
corepack pnpm typecheck
corepack pnpm vitest run --project main src/main/services/cybercolleague src/main/services/__tests__/CyberColleagueService.test.ts src/main/mcpServers/__tests__
corepack pnpm vitest run --project renderer src/renderer/config/__tests__/cybercolleagueNavigation.test.ts src/renderer/pages/settings/CyberColleagueSettings.test.tsx src/renderer/pages/settings/CyberColleagueWorkbench.test.tsx
```

---

## High-Impact Contribution Areas

1. **Deeper Material Readers (`cybercolleague/context/material_reader.py`)** — Richer table/figure extraction across complex `.docx`, `.xlsx`, `.pptx`, and multi-column PDFs.
2. **Offline / Local Speech & Vision Adapters (`cybercolleague/voice/`, `cybercolleague/agent/`)** — Zero-key local model presets (Ollama vision, bundled Faster-Whisper profiles).
3. **Desktop Shell Slimming (`stage3-app/`)** — Pruning unused inherited upstream dependencies to shrink installer size and build time.
4. **Reproducible Domain Samples (`examples/`)** — Realistic handoff benchmarks (academic paper vs. codebase check, contract redline diff, financial table reconciliation).

---

## Privacy & Git Hygiene

- Never commit `.env` files, API keys, screen captures, audio recordings, `data/`, or build outputs.
- All changes are licensed under [AGPL-3.0](LICENSE).
