# Product

## Register

product

## Users

CyberColleague serves knowledge workers, researchers, students, and small teams who carry a task across conversations, documents, browser tabs, terminals, and video meetings. They need an AI colleague that can understand the current work without repeated prompting, keep track of decisions and missing information, and safely move work forward.

The primary v0.1 user is an individual testing the desktop app on macOS or Windows. Their main task is to start or resume a goal, show the relevant work context, let CyberColleague investigate and act, and verify the result before accepting it.

## Product Purpose

CyberColleague is a context-aware desktop colleague, not another isolated chat window. It combines three capabilities:

1. Understand ongoing work from explicit user input, visible desktop context, files, and meetings.
2. Maintain one durable task brain across intake, research, execution, verification, review, and delivery.
3. Use tools to complete work end to end while making permissions, evidence, failures, and next actions visible.
4. Keep an ongoing conversational relationship through typed discussion and in-app video meetings, with both interaction modes contributing to the same task memory.

The v0.1 release succeeds when a new tester can install the app, pass readiness checks, start or resume one task, provide context, observe progress, approve sensitive actions, and receive a verified result without using a terminal.

## Brand Personality

Calm, proactive, trustworthy.

CyberColleague should feel like a capable colleague who notices context, explains what matters, and keeps moving. It should never feel theatrical, overly chatty, or mysteriously autonomous.

## Anti-references

- A CyberColleague feature embedded inside a visibly separate upstream product.
- A separate chatbot that waits for the user to restate all context.
- A surveillance product that reads screens, conversations, or files without clear user awareness and control.
- A dense enterprise dashboard that exposes internal implementation details instead of the task.
- An agent demo that celebrates tool calls but cannot verify or deliver a finished result.
- A workflow engine that forces ceremony for routine work or blocks progress on nonessential questions.

## Design Principles

1. **Own the product shell.** Cherry Studio may remain an internal engineering foundation, but users install, open, and navigate one product named CyberColleague. Upstream brands, marketplaces, and manual agent management do not appear in the primary experience.
2. **Stay in the work.** Capture context from the current task surface and return the user to their work quickly.
3. **Show the contract.** Always make the current task, phase, next action, permissions, and captured context inspectable.
4. **Earn autonomy.** Routine reversible work can proceed; paid, external, destructive, or irreversible actions require explicit approval.
5. **Finish with evidence.** A task is not done until the result is verified, delivered, and ready for user review.
6. **Recover gracefully.** Restarts, model failures, missing permissions, and partial work should produce a clear recovery path instead of a dead end.
7. **Conversation is the workspace.** Quick intake and deep research remain visible and structured, but the user can always talk naturally instead of operating the project only through forms and buttons.

## Accessibility & Inclusion

Target WCAG 2.1 AA for the desktop interface. All primary workflows must support keyboard navigation, visible focus, screen-reader labels, reduced motion, light and dark themes, and status communication that does not rely on color alone. Chinese and English copy must remain concise and understandable without specialist AI terminology.
