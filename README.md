# CyberColleague 🤖💼

AI Meeting Assistant that joins your meetings, listens, understands, and acts.

## Features

- **Join Meetings** — Connect to Zoom, Teams, Google Meet as a virtual participant
- **Real-time Voice** — Listen and speak using natural speech (STT + TTS)
- **Screen Understanding** — See shared screens and understand visual content
- **Smart Notes** — Automatically extract decisions and action items
- **Task Execution** — Write code, search web, send messages on your behalf
- **Memory** — Remember past meetings and user preferences

## Architecture

CyberColleague is built as a plugin package on top of **Hermes Agent**:

```
CyberColleague (meeting plugins + voice bridge)
        ↓
Hermes Agent (core agent framework — reused)
        ↓
Pipecat (voice pipeline — reused)
MeetingBaas (meeting SDK — reused)
```

## Quick Start

### 1. Install

```bash
git clone <repo>
cd CyberColleague
uv venv
source .venv/bin/activate
uv pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your API keys
```

### 3. Run

```bash
# Start web UI
cybercolleague server

# Or join a meeting directly
cybercolleague meeting join --url "https://zoom.us/j/..." --platform zoom
```

## Project Structure

```
cybercolleague/
├── meeting/           # Meeting state machine, context, transcript
├── voice/             # Pipecat ↔ Hermes voice bridge
├── plugins/
│   ├── meeting/       # Zoom, Teams, Meet plugins
│   ├── voice/         # Voice processing plugins
│   └── memory/        # Memory plugins
├── ui/                # FastAPI web application
├── tests/             # Unit tests
└── cli.py             # CLI entry point
```

## Development

### Run Tests

```bash
pytest cybercolleague/tests/ -v
```

### Git Workflow

```bash
# Make changes
git add -A
git commit -m "feat: ..."
```

## License

MIT
