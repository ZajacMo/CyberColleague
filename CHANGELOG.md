# Changelog

## [0.2.0] - 2026-12-22

### Added

- **1-Key Quick Setup & Hot-Reloading Bridge (`setup_status`, `setup_configure`, `runtime_status`, `reload_runtime_config`)**: Configure screen/material understanding and bilingual Whisper voice transcription from one in-app card without manually editing `.env` files or restarting the desktop app.
- **Visible, Switchable, No-Drift Execution Model Pinning**: Dedicated execution model picker directly in the workbench (`ManagedExecutor.inspectExecutionModels`), refusing silent fallback to unrelated providers when a pinned model is disabled.
- **Zero-Key Reproducible Conflict-Audit Sample (`examples/conflict-audit-demo/` & `load_sample_task` / `resolve_sample_task`)**: 1-click guided walkthrough inside the workbench demonstrating cross-document conflict detection, single blocker clarification, and post-write verified local file delivery (`q4_cost_latency_audit.md`).
- **Focused Product Shell Navigation**: Purified default desktop navigation to the AI Colleague Workbench and Deliverable Files (`cybercolleague`, `files`), hiding inherited generic chat-client clutter.
- **Automated CI, Cross-Platform Release Installers & Community Docs**: Added GitHub Actions CI (`ci.yml`), automated Windows x64 (`.exe`) and macOS Apple Silicon (`.dmg` / `.zip`) release packaging (`release.yml`), `CONTRIBUTING.md`, `SECURITY.md`, and Issue/PR templates.
- **Async Multiplexed Python Bridge, Windows Win32 Window Semantics & Hard Execution Boundary Guard**: Non-blocking JSON-RPC read paths, Win32 foreground window/document page probes, deterministic `executionBoundaryGuard.ts` tool interception, and disabled inherited upstream telemetry (`upstreamBoundary.ts`).

### Previous Unreleased Notes

### Added

- A bundled open-source Faster-Whisper Small model and its Silero VAD runtime for offline Chinese-English transcription in desktop test builds.
- Time-aligned live intake memory that links every transcribed speech segment to the exact screen frame visible when it was spoken and sends both to background understanding.
- One-button phase-one information intake that starts shared-screen capture and local microphone recording together, then submits the local Faster-Whisper transcript and final visual context when stopped.
- `BrainSession`, `BrainPhase`, and `BrainMemoryLayer` for a shared three-phase task brain.
- `BrainSession.build_brain_handoff()` so Cherry/Hermes execution agents can consume shared memory instead of a one-off final prompt.
- Service, HTTP API, CLI, and JSON-RPC bridge entry points for starting a brain, switching phase, writing memory, and reading brain handoff.
- Cherry Studio MCP `health_check` tool for bridge availability and cwd/python diagnostics.
- Cherry Studio MCP `brain_start` tool that initializes the shared brain and first-phase checklist together.
- Cherry Studio MCP tools for brain handoff, phase switching, and shared memory writes.
- Cherry Studio MCP `brain_recall_long_term` tool that recalls Hermes built-in `MEMORY.md`/`USER.md` plus workspace `agent-memory` into the shared brain `long_term` layer.
- Shared brain architecture documentation covering Cherry Studio, CyberColleague, and Hermes responsibilities.
- `cybercolleague workflow resume` resumes the latest persisted workflow by default and prints the compact handoff package.
- `WorkflowService.resume_workflow()` and `WorkflowService.get_latest_workflow()` for product surfaces that need a "continue where I left off" entry point.

### Changed

- Phase-one intake now uses the open-source Silero browser VAD to create natural pause-delimited 16 kHz WAV utterances instead of repeatedly stopping a `MediaRecorder` on a fixed timer.
- Stopping intake flushes the final in-progress utterance, returns the generated reply directly to the renderer, and keeps that reply visible even if the bridge persistence acknowledgement times out.
- “Start new task” now resets the persisted task brain before accepting the next goal, so a new task cannot silently inherit the previous task's goal or conversation.
- Managed model text deltas are accumulated into complete response blocks instead of retaining only the last streamed delta.
- Quiet laptop microphone speech uses a more sensitive local VAD threshold while known silence hallucinations remain filtered.
- Live intake now ignores silence hallucinations such as video-style “点赞/转发” phrases, keeps recognized segments out of the chat transcript, and produces one concise Chinese follow-up only after intake ends.
- Upgrades automatically remove the obsolete raw-transcript echoes and English four-question fallback replies created by earlier desktop builds.
- Each microphone chunk now carries the capture ID that was current when the audio was emitted, so delayed transcription cannot attach speech to a later screen.
- Desktop capture now keeps one continuous capture history for the active task instead of replacing its in-memory frame index on every screenshot.
- Simplified the intake surface to one visible start/stop action; internal checklists, material forms, Agent setup, camera, mute, speaker, and meeting controls are no longer shown to users.
- Removed the legacy standalone WebRTC prototype and stale internal demo guide from the product repository.
- Split CyberColleague long-term workspace recall into a dedicated provider module so the future Hermes backend can replace it cleanly.
- Added `hermes-memory` as a first-class context source for shared brain recall.
- `LiveSession.start_task()` now records the task goal into the shared workflow/brain session before building the phase-1 checklist.
- Updated README status, testing counts, and workflow recovery commands to match the current implementation.
- Kept the workflow API smoke wrapper quiet so its stdout remains parseable JSON.

## [0.1.0] - 2026-05-23

### Added

#### Core Framework
- `MeetingAgent` — LLM agent with tool calling loop
- `MeetingState` — State machine with 8 states (IDLE, CONNECTING, JOINED, LISTENING, SPEAKING, EXECUTING, LEAVING, LEFT)
- `TranscriptManager` — Sliding window transcript with callbacks
- `ActionExtractor` — Rule-based decision/action extraction (Chinese + English)
- `MeetingContext` — LLM prompt builder for meeting scenarios

#### Tools (6 implemented)
- `read_file` / `write_file` — File operations
- `shell_exec` — Shell command execution with safety checks
- `http_request` — HTTP client
- `send_slack_message` — Slack notifications
- `capture_screen` — Webpage screenshots via Playwright

#### Voice
- `VoiceAgentBridge` — Pipecat ↔ Agent bridge
- `create_voice_pipeline` — Pipecat 1.2.1 compatible pipeline
- VAD (Silero), STT (Whisper), TTS (Edge) configuration

#### Meeting Plugins
- `MeetingPlugin` base class
- `ZoomMeetingPlugin` — MeetingBaas integration (placeholder)
- `TeamsMeetingPlugin` — Placeholder
- `GoogleMeetPlugin` — Placeholder

#### Web UI
- FastAPI application with CORS
- REST API: meetings CRUD, transcript, health
- WebSocket for real-time updates

#### CLI
- `cybercolleague server` — Start web UI
- `cybercolleague meeting list` — List active meetings
- `cybercolleague meeting join` — Join a meeting (placeholder)
- `cybercolleague meeting leave` — Leave a meeting

#### Tests
- 20 unit tests, all passing
- State machine transitions
- Action extraction (Chinese + English)
- Transcript management

### Known Issues
- Voice pipeline blocked by pyaudio dependency
- Meeting join requires MeetingBaas API key
- Kimi API returns 403 (using Xiaomi as fallback)

### Technical Decisions
- **LLM**: Xiaomi mimo-v2.5-pro (Kimi API restricted)
- **Framework**: Standalone agent (not Hermes plugin yet)
- **Voice**: Pipecat 1.2.1 (latest stable)
- **Testing**: pytest with asyncio support
