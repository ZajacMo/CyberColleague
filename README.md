# CyberColleague

An end-to-end desktop colleague that watches the work you choose to share, listens to your explanation, understands the project, and acts.

> **Status**: v0.1 desktop test release in progress — the end-to-end workflow and macOS package are working; Windows CI acceptance and meeting-provider integration are still pending.

CyberColleague is its own desktop product. A Cherry Studio fork is used only as
an internal engineering foundation for:
windowing, model/provider connectivity, MCP, permissions, cross-platform
packaging, and tool execution. Testers use the CyberColleague workspace only;
they do not need to install Cherry Studio or create an Agent. CyberColleague
owns the user experience, phased context understanding, workflow state,
execution boundaries, and automatic research/execution/review coordination.
The current long-term recall layer reads Hermes built-in `MEMORY.md`/`USER.md`
when present and falls back to the internal `agent-memory` workspace journal.

## What Works Now

| Feature | Status | Notes |
|---------|--------|-------|
| **Agent Core** | ✅ Working | LLM + tool calling loop with Xiaomi mimo-v2.5-pro |
| **File Tools** | ✅ Working | read_file, write_file |
| **Shell Tool** | ✅ Working | shell_exec with safety checks |
| **HTTP Tool** | ✅ Working | http_request |
| **Screen / Context Intake** | ✅ Working | Screen observation, capture store, context events, material reader |
| **Slack Notify** | ⚠️ Code ready | Needs SLACK_BOT_TOKEN |
| **Meeting State** | ✅ Working | State machine with 8 states |
| **Transcript** | ✅ Working | Sliding window management |
| **Action Extraction** | ✅ Working | Rule-based decision extraction |
| **Shared Brain Session** | ✅ Working | Three phases share one task memory instead of passing a final prompt |
| **Workflow Engine** | ✅ Working | Intake, clarification, planning, execution boundary, verification, delivery, review |
| **Workflow Persistence** | ✅ Working | Snapshots, list/status/next/handoff/resume |
| **Desktop Workbench** | ✅ Working | Start/resume/status/recovery surface with an automatically managed execution colleague; no Agent setup |
| **Persistent Conversation** | ✅ Working | Streaming two-way task conversation is visible in the workbench and restored after restart |
| **Phase-one Information Intake** | ✅ Working | One button starts shared-screen capture plus local microphone recording; stopping it sends the locally transcribed explanation and final screen context into the colleague conversation |
| **Packaged Bridge** | ✅ Working | Standalone local runtime included in desktop builds; no separate Python installation required for testers |
| **macOS arm64 Package** | ✅ Working | Verified DMG; fresh-profile bridge, database, and rendered-window smoke test pass |
| **Windows x64 Package** | 🚧 CI ready | Native build and launch smoke workflow is committed; CI acceptance remains |
| **Web UI / API** | ✅ Working | FastAPI + WebSocket + workflow REST API |
| **CLI** | ✅ Working | server, live, meeting, workflow commands |
| **Local Voice Intake** | ✅ Working | Bundled microphone recording and local Faster-Whisper transcription; no browser dictation or separate Python installation required |
| **External Meeting Join** | ❌ Blocked | Automatic Zoom, Teams, and Meet joining needs a MeetingBaas API key |

## Architecture Direction

```text
Internal desktop foundation (Cherry Studio fork)
  -> providers, MCP, permissions, knowledge, agent execution, packaging
  -> hidden behind the CyberColleague product workflow

CyberColleague BrainSession
  -> phase 1 shared-screen + voice intake and first-layer questions
  -> phase 2 deep research, material study, risk discovery, deeper questions
  -> phase 3 execution handoff, tool results, verification, delivery
  -> one shared work state, context store, event log, and memory model
  -> exposed to the automatically managed executor through the stage3-app cybercolleague MCP server

Hermes-Compatible Memory
  -> durable user, project, decision, and lesson memory
  -> currently reads Hermes ~/.hermes/memories/MEMORY.md and USER.md
  -> also reads workspace memory/FACT.md and memory/JOURNAL.jsonl
```

See [Shared Brain Session Architecture](docs/BRAIN_SESSION_ARCHITECTURE.md),
[Desktop Foundation](docs/CHERRY_STUDIO_INTEGRATION.md), and the
[Live Kickoff Workflow](docs/LIVE_KICKOFF_WORKFLOW.md).

## Quick Start

### Prerequisites

- Python 3.10+
- `uv` (Python package manager)
- API keys (see Configuration)

### Installation

```bash
cd /path/to/CyberColleague

# Create virtual environment
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install -e .
```

### Configuration

```bash
# Copy example config
cp .env.example .env

# Edit .env with your keys:
# XIAOMI_API_KEY=your_key_here          # Required for LLM
# SLACK_BOT_TOKEN=xoxb-...              # Optional, for Slack notifications
# MEETINGBAAS_API_KEY=your_key_here     # Optional, for joining meetings
```

> **Note**: The project reads API keys from `.env` file or environment variables.
> For Xiaomi API, the key should be obtained from token-plan-cn.xiaomimimo.com.

### Running

```bash
# Start web UI
.venv/bin/python -m cybercolleague.cli server
# Or: cybercolleague server

# Run tests
uv run pytest cybercolleague/tests -q

# See what to resume from persisted workflow state
uv run cybercolleague workflow list
uv run cybercolleague workflow resume

# Start and inspect a shared brain session
uv run cybercolleague workflow brain-start --goal "Complete the current project"
uv run cybercolleague workflow brain-memory --id <session_id> --layer research --text "Key finding"
uv run cybercolleague workflow brain-handoff --id <session_id>

# Run workflow smoke tests
uv run python scripts/workflow_smoke.py
uv run python scripts/workflow_api_smoke.py

# Start live watch-and-chat mode
uv run cybercolleague live --no-screen

# Test agent directly
.venv/bin/python -c "
import asyncio
from cybercolleague.agent.core import MeetingAgent

async def test():
    agent = MeetingAgent()
    resp = await agent.process('Hello!', 'You are a helpful assistant')
    print(resp)

asyncio.run(test())
"
```

### Desktop Development

```bash
cd stage3-app
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

In the desktop app, open **Settings → CyberColleague** to start or resume the durable desktop session.

Build and smoke-test the current platform package:

```bash
# From the repository root, install the bridge build dependency once.
.venv/bin/python -m pip install pyinstaller

cd stage3-app
corepack pnpm build:bridge
corepack pnpm build:unpack
corepack pnpm smoke:packaged
```

The cross-platform release workflow is in `.github/workflows/v0.1-desktop.yml`.

## Project Structure

```
cybercolleague/
├── __init__.py              # Package init
├── config.py                # Settings (pydantic)
├── logging_config.py        # Structured logging
├── cli.py                   # CLI entry point
├── agent/
│   ├── __init__.py
│   └── core.py              # LLM + tool calling loop
├── meeting/
│   ├── __init__.py
│   ├── state.py             # Meeting state machine
│   ├── context.py           # LLM prompt builder
│   ├── transcript.py        # Transcript management
│   └── action_extractor.py  # Decision extraction
├── voice/
│   ├── __init__.py
│   ├── bridge.py            # Pipecat ↔ Agent bridge
│   └── pipeline.py          # Voice pipeline config
├── context/                 # Screen/material intake and event tracking
├── workflow/                # Intake → clarification → plan → execute → verify loop
├── plugins/
│   ├── meeting/             # Zoom, Teams, Meet plugins
│   ├── voice/               # Voice processing plugins
│   └── memory/              # Memory plugins
├── tools/
│   ├── __init__.py
│   ├── file_tools.py        # File read/write
│   ├── shell_tools.py       # Shell execution
│   ├── web_tools.py         # HTTP requests
│   ├── notify_tools.py      # Slack notifications
│   └── screen_tools.py      # Screen capture
├── ui/
│   ├── __init__.py
│   └── main.py              # FastAPI web app
└── tests/                   # Unit tests
    └── 383 workflow, context, meeting, voice, API, packaging, and CLI tests
```

## Development Status

### Completed ✅

1. **Agent Core** — LLM API integration with tool calling
2. **Tool Framework** — 6 tools implemented (file, shell, http, slack, screen)
3. **Meeting State** — Full state machine with validation
4. **Transcript** — Sliding window with callbacks
5. **Action Extraction** — Rule-based Chinese/English extraction
6. **Context Intake** — screen/resource observation, source inference, pinned context, event log
7. **Shared Brain Session** — quick intake, deep research, and execution share one task memory
8. **Workflow Engine** — goal intake, deferred clarification, planning, readiness, execution boundary, review loop
9. **Workflow Service/API/CLI** — persisted snapshots plus status, next action, handoff, and resume
10. **Live Session** — stage-1 watch-and-chat loop with checklist-driven follow-up
11. **Desktop Workbench** — persistent start/resume/status/recovery entry point with packaged bridge runtime
12. **Conversation and Information Intake** — visible streaming discussion, restored history, one-button shared-screen capture, bundled local microphone transcription, and fresh visual context
13. **macOS Packaging** — arm64 app builds and passes a fresh-profile launch smoke test
14. **Tests** — Python and desktop suites cover workflow, conversation, meeting entry, persistence, and packaging

### In Progress 🚧

1. **Windows Acceptance** — the native x64 CI build and packaged-app smoke test need their first successful run
2. **Provider Integrations** — Slack and MeetingBaas need real credentials
3. **Package Optimization** — the inherited desktop dependency set still needs further reduction

### Blocked ❌

| Blocker | Solution |
|---------|----------|
| MeetingBaas API key | Sign up at meetingbaas.com |
| Slack token | Create app at api.slack.com |

## Known Issues

1. **Kimi API 403** — Kimi coding API restricts client types. Using Xiaomi mimo-v2.5-pro as alternative.
2. **Config caching** — pydantic-settings caches .env values; modify config.py requires `uv pip install -e .`
3. **Ruff debt** — Existing import/typing/FastAPI style warnings are not yet cleaned up.

## Workflow Recovery

When returning to the project after a break:

```bash
# List saved sessions with health and next intent
uv run cybercolleague workflow list

# Resume the latest session and print the operator handoff package
uv run cybercolleague workflow resume

# Resume a specific session
uv run cybercolleague workflow resume --id <session_id>

# Inspect the next assistant-facing action for a specific session
uv run cybercolleague workflow next --id <session_id>

# Inspect the shared brain handoff for Cherry/Hermes execution
uv run cybercolleague workflow brain-handoff --id <session_id>
```

## Testing

```bash
# Run all tests
uv run pytest cybercolleague/tests -q

# Run specific test
uv run pytest cybercolleague/tests/test_workflow_service.py -q

# Test with coverage
uv run pytest cybercolleague/tests --cov=cybercolleague --cov-report=html
```

## License

MIT
