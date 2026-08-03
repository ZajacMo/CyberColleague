# CyberColleague v0.1 Release Plan

## Release Goal

Ship a desktop build that a new tester can install on macOS or Windows and use to complete one real task from context intake through verified delivery without opening a terminal.

This is an internal testing release. Meeting-provider automation, organization-wide administration, and every external integration are not release blockers unless they break the core desktop workflow.

## Product Position

CyberColleague is a context-aware desktop colleague with an end-to-end execution loop.

It combines:

- current-work awareness from conversation, files, screen context, and meetings;
- one durable task brain across intake, research, planning, execution, verification, review, and delivery;
- safe tool execution with visible permissions and evidence;
- recovery after app, bridge, or task interruption.

### Lessons from Superpowers

[obra/superpowers](https://github.com/obra/superpowers) turns planning, test-driven implementation, systematic debugging, review, and verification into explicit reusable workflows.

CyberColleague should adopt the same evidence-first discipline:

- every task has one visible next action;
- implementation work has an explicit plan;
- failures trigger diagnosis and retry rather than optimistic completion;
- delivery is blocked until verification evidence exists;
- task state survives process and app restarts.

CyberColleague differs by applying this discipline to general desktop work rather than only software development.

### Lessons from WeCom Dayuan

Public reporting describes WeCom's "Dayuan" agent as an assistant embedded in the existing work surface. It can use the current screen plus group chats, documents, meetings, mail, and calendars without asking the user to restate all context.

CyberColleague should match the low-friction interaction:

- one persistent desktop entry point;
- current-context awareness without switching to a separate workflow;
- concise summaries of unread work, decisions, and next actions;
- explicit visibility into what context was captured.

CyberColleague's intended differentiation is broader cross-application context, video-meeting participation, and an end-to-end act-verify-deliver loop.

## v0.1 Golden Path

1. Install and launch the desktop app.
2. Open CyberColleague from the app navigation.
3. Run readiness checks for the local runtime, workspace, persistence, model, and screen permission.
4. Start a new task or resume the latest task.
5. Add user text, a file, or the current screen as task context.
6. See the current phase, known information, missing information, plan, and next action.
7. Let routine reversible work proceed; approve sensitive actions explicitly.
8. See execution progress and failures.
9. Receive a result with verification evidence.
10. Review, request changes, or approve delivery.
11. Restart the app and resume the same task.

## Release Gates

### P0: Must Pass

- Python workflow tests pass.
- Desktop tests and main-process type checking pass.
- The CyberColleague bridge works in a packaged app without requiring a developer checkout.
- macOS arm64 and Windows x64 packages build.
- First-run readiness reports actionable failures.
- A visible desktop surface supports start, resume, status, and recovery.
- Screen capture is opt-in, permission-aware, and storage-bounded.
- Session state remains isolated and recoverable after bridge restart.
- Verification is required before delivery.
- No API key, token, captured screen, or task memory is exposed in logs.

### P1: Required Before External Beta

- macOS x64 package build.
- Automatic update feed separated from upstream Cherry Studio.
- Product name, app ID, icons, protocol, and release metadata use CyberColleague identity.
- Chinese and English UI copy.
- Keyboard navigation, visible focus, reduced motion, and non-color status cues.
- Crash and bridge diagnostics can be exported without private task content by default.
- Signed Windows installer and signed/notarized macOS build.

### P2: Follow-up

- MeetingBaas-based meeting join.
- Full microphone, speaker, STT, and TTS acceptance on both platforms.
- Slack and enterprise collaboration integrations.
- Dedicated Hermes-compatible long-term memory backend.
- Organization policy, audit, and administration.

## Workstreams

### 1. Runtime and Packaging

- Package the Python bridge and required dependencies per operating system.
- Resolve runtime and state paths through Cherry's path registry.
- Move the bridge process into the main-process lifecycle system.
- Add packaged-runtime smoke tests.

### 2. Desktop Product Surface

- Add a CyberColleague entry point that stays close to the user's work.
- Show readiness, current task, stage progression, next action, permissions, recent activity, and recovery.
- Provide clear empty, loading, failure, permission, and disconnected states.
- Use the existing Cherry design system and shared UI primitives.

### 3. Reliability and Privacy

- Bound capture count and disk usage.
- Make capture retention and deletion visible.
- Redact secrets and private context from logs and diagnostic exports.
- Exercise restart, timeout, corrupted state, unavailable model, denied screen permission, and low-disk cases.

### 4. End-to-End Acceptance

- Build platform packages in CI.
- Run the golden path with a real model.
- Run one screen-context task and one file-context task.
- Confirm restart and resume.
- Record verification evidence and known non-blocking limitations.

## Current Baseline

Verified on 2026-07-30:

- Python: 371 passed, 4 skipped.
- Desktop: 10,276 passed, 76 skipped.
- Desktop type checking, formatting, i18n validation, and lint pass with no errors.
- The macOS arm64 app and DMG build successfully. The DMG passes image checksum verification, while the final packaged app passes a fresh-profile smoke test that requires the bundled bridge to answer `ping`, the database to initialize, and a real `CyberColleague` renderer window to appear.
- The packaged standalone bridge answers a real JSON-RPC ping without Python installed separately.
- The desktop product surface can start or resume the stable `desktop:primary` session and display status, phase, progress, next action, readiness, and recovery.
- CyberColleague is a persistent first-class sidebar destination at `/app/cybercolleague`, including for existing profiles whose saved sidebar preferences predate v0.1.
- Starting or continuing a task runs through an automatically managed, headless CyberColleague execution session. Users never need to open the generic Agent page, create an Agent, or enable the Agent API server.
- The packaged macOS app completed a credentialed DeepSeek V4 golden path: it selected the configured model from SQLite, created the managed agent/session, executed a read-only workspace tool, verified the result, and moved the shared task brain to delivered.
- Intermediate execution narration stays in the internal transcript; the CyberColleague workspace displays only the final delivery block.
- The managed executor, CyberColleague MCP tools, and automatic execution tracker all use the same `desktop:primary` task brain. Research, execution, and review roles are coordinated internally and surfaced only as task status, permissions, and results.
- Bridge state survives process restarts and remains isolated by session.
- Screen capture retention is bounded to 200 records and 256 MB by default.
- Product identity, app ID, executable, icon, release metadata, and primary protocol use CyberColleague branding. The legacy `cherrystudio://` protocol remains registered for compatibility.
- macOS package size is currently about 1.1 GB because v0.1 inherits the full desktop dependency set.
- Internal macOS artifact: `stage3-app/dist/CyberColleague-0.1.0-arm64.dmg` (211 MB).
- macOS artifact SHA-256: `b5b1311731ff1233af91830a4f677656d076b9bb0c07a29b60ff1b95d49450ab`.

Remaining release checks:

- run the committed Windows x64 workflow on a native GitHub Actions runner and retain the successful artifact;
- complete one credentialed real-model golden-path acceptance on Windows;
- sign/notarize packages before distribution outside the internal test group.
