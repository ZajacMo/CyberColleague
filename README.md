# CyberColleague 🤖💼

AI Meeting Assistant that joins your meetings, listens, understands, and acts.

> **Status**: 🚧 Active Development — Core framework complete, integration in progress

## What Works Now

| Feature | Status | Notes |
|---------|--------|-------|
| **Agent Core** | ✅ Working | LLM + tool calling loop with Xiaomi mimo-v2.5-pro |
| **File Tools** | ✅ Working | read_file, write_file |
| **Shell Tool** | ✅ Working | shell_exec with safety checks |
| **HTTP Tool** | ✅ Working | http_request |
| **Screen Capture** | ⚠️ Code ready | Needs playwright install |
| **Slack Notify** | ⚠️ Code ready | Needs SLACK_BOT_TOKEN |
| **Meeting State** | ✅ Working | State machine with 8 states |
| **Transcript** | ✅ Working | Sliding window management |
| **Action Extraction** | ✅ Working | Rule-based decision extraction |
| **Web UI** | ✅ Working | FastAPI + WebSocket API |
| **CLI** | ✅ Working | server, meeting commands |
| **Voice Pipeline** | ❌ Blocked | Needs pyaudio + portaudio |
| **Meeting Join** | ❌ Blocked | Needs MeetingBaas API key |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    CyberColleague                            │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │   Web UI    │  │    CLI      │  │   Meeting Plugins   │  │
│  │  (FastAPI)  │  │  (argparse) │  │  (Zoom/Teams/Meet)  │  │
│  └──────┬──────┘  └──────┬──────┘  └─────────────────────┘  │
│         │                │                                   │
│  ┌──────┴────────────────┴─────────────────────────────┐    │
│  │              MeetingAgent (LLM + Tools)              │    │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌───────────┐  │    │
│  │  │read_file│ │shell_   │ │http_    │ │send_slack │  │    │
│  │  │write_   │ │exec     │ │request  │ │_message   │  │    │
│  │  │file     │ │         │ │         │ │           │  │    │
│  │  └─────────┘ └─────────┘ └─────────┘ └───────────┘  │    │
│  └──────────────────────────────────────────────────────┘    │
│         │                                                    │
│  ┌──────┴──────────────────────────────────────────────┐     │
│  │              Meeting State Machine                   │     │
│  │  IDLE → CONNECTING → JOINED → LISTENING → ...      │     │
│  └──────────────────────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    │  External APIs    │
                    │  Xiaomi LLM       │
                    │  (mimo-v2.5-pro)  │
                    └───────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.10+
- `uv` (Python package manager)
- API keys (see Configuration)

### Installation

```bash
cd /workspace/projects/Tool/CyberColleague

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
pytest cybercolleague/tests/ -v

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
    ├── test_meeting_state.py
    ├── test_action_extractor.py
    ├── test_transcript.py
    └── test_voice_bridge.py
```

## Development Status

### Completed ✅

1. **Agent Core** — LLM API integration with tool calling
2. **Tool Framework** — 6 tools implemented (file, shell, http, slack, screen)
3. **Meeting State** — Full state machine with validation
4. **Transcript** — Sliding window with callbacks
5. **Action Extraction** — Rule-based Chinese/English extraction
6. **Web UI** — REST API + WebSocket
7. **CLI** — server and meeting commands
8. **Tests** — 20 tests passing

### In Progress 🚧

1. **Voice Pipeline** — Pipecat integration blocked by pyaudio
2. **Meeting Join** — MeetingBaas integration needs API key
3. **End-to-End** — Full flow testing pending

### Blocked ❌

| Blocker | Solution |
|---------|----------|
| pyaudio not installed | `apt-get install portaudio19-dev && pip install pyaudio` |
| MeetingBaas API key | Sign up at meetingbaas.com |
| Slack token | Create app at api.slack.com |

## Known Issues

1. **Kimi API 403** — Kimi coding API restricts client types. Using Xiaomi mimo-v2.5-pro as alternative.
2. **Config caching** — pydantic-settings caches .env values; modify config.py requires `uv pip install -e .`
3. **Voice not functional** — Local audio transport requires system audio libraries.

## Testing

```bash
# Run all tests
pytest cybercolleague/tests/ -v

# Run specific test
pytest cybercolleague/tests/test_meeting_state.py -v

# Test with coverage
pytest cybercolleague/tests/ --cov=cybercolleague --cov-report=html
```

## Git History

```
eeeceeb fix: tested and verified all commands
cb7cded docs: update README
fdd541f fix: update voice pipeline for Pipecat 1.2.1
9d638a5 feat: add Web UI, CLI, tests
ac16131 feat: add voice bridge and meeting plugins
0b5d9a5 feat: add core meeting modules
0d0c754 chore: initialize project
```

## License

MIT
