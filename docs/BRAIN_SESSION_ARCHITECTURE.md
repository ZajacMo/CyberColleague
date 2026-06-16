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
- Hermes memory provides long-term user, project, decision, and lesson memory.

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

## Hermes Role

Hermes memory should be attached as the long-term memory provider, not as a
replacement for the workflow state:

- Recall before asking the user.
- Store stable user/project decisions in long-term memory.
- Store one-off progress and lessons in an episodic journal.
- Feed relevant long-term facts back into `BrainSession` as `long_term` memory
  items with provider metadata.

## Current Implementation Step

The first code step introduces:

- `BrainPhase`
- `BrainMemoryLayer`
- `BrainSession`
- `BrainSession.remember()`
- `BrainSession.recall_memory()`
- `BrainSession.build_brain_handoff()`

The existing `WorkflowSession` remains intact. This lets us migrate product
entry points gradually and keep the current test suite stable.
