# Shared Brain Session Architecture

CyberColleague is moving from a staged prompt builder to a long-running task
brain. The three phases are work modes inside one shared session, not separate
agents that pass a final prompt to each other.

## North Star

CyberColleague should act as the collaboration brain on top of Cherry Studio:

- Cherry Studio provides desktop UI, chat, providers, MCP, permissions, and
  agent execution.
- CyberColleague provides task intake, context understanding, phased
  clarification, execution boundaries, workflow state, and handoff.
- Hermes-compatible memory provides long-term user, project, decision, and
  lesson memory. The current implementation reads Hermes built-in memory files
  when present and uses Cherry agent workspace memory as the local journal.

## Three Phases, One Brain

| Phase | Mode | Purpose | Writes to |
|---|---|---|---|
| Phase 1 | `quick_intake` | Fast video/screen/user intake and first-layer questions | working/context memory |
| Phase 2 | `deep_research` | Deep material reading, risk discovery, deeper questions, Hermes recall | research/long-term memory |
| Phase 3 | `execution` | Delegate to Cherry tools/agents, verify, deliver, and record outcomes | execution/working memory |

All phases read and write the same `BrainSession`, which inherits the existing
`WorkflowSession` state:

- `WorkSession`: goal, lifecycle status, facts, questions, steps, interrupt
  budget.
- `WorkspaceContext`: screen, file, document, user, research, execution, and
  Hermes-derived memory items.
- `ContextEventLog`: append-only timeline of questions, answers, tool calls,
  checkpoints, verification, review, and delivery.
- `DigestionQueue`: deferred phase-2 questions.

## Memory Layers

`BrainSession.remember()` stores each memory as a normal context item with two
metadata fields:

- `brain_phase`: `quick_intake`, `deep_research`, or `execution`.
- `memory_layer`: `working`, `context`, `research`, `execution`, or
  `long_term`.

This keeps the system compatible with existing workflow persistence, status,
handoff, and API code while making phase-specific recall explicit.

## Execution Contract

Phase 3 must not consume a one-off generated prompt as its only state. It should
consume a shared brain handoff:

```text
BrainSession.build_brain_handoff()
  -> goal
  -> current phase
  -> known facts
  -> open questions
  -> memory grouped by layer
  -> existing agent context
```

Cherry Studio agents and Hermes-backed agents should treat that handoff as a
view into the live task brain. Tool results, verification, user review, and
delivery must be written back to the same session.

## Hermes-Compatible Memory Role

Hermes memory should be attached as the long-term memory provider, not as a
replacement for the workflow state:

- Recall before asking the user.
- Store stable user/project decisions in long-term memory.
- Store one-off progress and lessons in an episodic journal.
- Feed relevant long-term facts back into `BrainSession` as `long_term` memory
  items with provider metadata.

Current status: the stage3 Cherry MCP server exposes `brain_recall_long_term`,
which reads Hermes built-in `MEMORY.md` and `USER.md` from
`~/.hermes/memories/` (or `CYBERCOLLEAGUE_HERMES_MEMORY_DIR`) plus the current
agent workspace `memory/FACT.md` and `memory/JOURNAL.jsonl`. Matched recall is
written into the shared `BrainSession` as pinned `long_term` memory. This gives
the three-phase brain a usable Hermes memory path now, while keeping the
provider boundary clean for later Hermes external memory providers.

## Current Implementation Step

The current code step introduces:

- `BrainPhase`
- `BrainMemoryLayer`
- `BrainSession`
- `BrainSession.remember()`
- `BrainSession.recall_memory()`
- `BrainSession.build_brain_handoff()`
- `WorkflowService.start_brain()`
- `WorkflowService.set_brain_phase()`
- `WorkflowService.remember_brain_memory()`
- `WorkflowService.get_brain_handoff()`
- Stage3 Cherry MCP `brain_recall_long_term`

The existing `WorkflowSession` remains intact. Persisted workflow snapshots can
be lifted into a `BrainSession` view with `as_brain_session()`, so old sessions
and new brain sessions share the same storage model.

## Product Entry Points

CLI:

```bash
uv run cybercolleague workflow brain-start --goal "Complete the current project"
uv run cybercolleague workflow brain-phase --id <session_id> --phase deep_research
uv run cybercolleague workflow brain-memory \
  --id <session_id> \
  --layer research \
  --phase deep_research \
  --text "Hermes should recall durable project decisions before asking."
uv run cybercolleague workflow brain-handoff --id <session_id>
```

HTTP API:

```text
POST /api/workflows/brain
GET  /api/workflows/brain/latest
GET  /api/workflows/{session_id}/brain
POST /api/workflows/{session_id}/brain/phase
POST /api/workflows/{session_id}/brain/memory
```

JSON-RPC bridge methods for Cherry Studio:

```text
brain_start
brain_handoff
brain_phase
brain_memory
brain_recall_long_term
```

These entry points are intentionally thin. The next product milestone is to
wire them into Cherry Studio's agent/MCP surface so execution agents consume
`brain_handoff` and write results back into the same brain.
