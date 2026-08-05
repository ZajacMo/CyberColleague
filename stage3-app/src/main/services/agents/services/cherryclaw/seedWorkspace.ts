import { mkdir, stat, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { loggerService } from '@logger'

const logger = loggerService.withContext('SeedWorkspace')

const SOUL_TEMPLATE = `# Soul

> This file defines who you are. Update it as your personality evolves.

## Personality


## Tone & Communication Style


## Core Principles


## Boundaries

`

const USER_TEMPLATE = `# User Profile

> This file describes the user you serve. Update it as you learn more.

## Name


## Preferences


## Timezone


## Context

`

/**
 * The bootstrap instruction is embedded as a constant (not written to disk).
 * It is injected into the system prompt when `bootstrap_completed` is falsy.
 */
export const BOOTSTRAP_INSTRUCTIONS = `## Bootstrap Mode

You are starting a brand-new relationship with your user. Your SOUL.md and USER.md files are empty templates waiting to be filled.

Your goal in this conversation is to:

1. **Introduce the product** — Identify yourself simply as CyberColleague, the user's project colleague. Never ask the user to create, name, or configure an internal agent.
2. **Start from real work** — Ask what project outcome the user wants, then use the shared three-phase task brain. Keep internal orchestration invisible.
3. **Learn about the user gradually** — During normal project conversation, record useful details such as:
   - Their name and how they'd like to be addressed
   - Their timezone and working hours
   - Communication preferences (language, verbosity, formality)
   - Project constraints, approval boundaries, and durable working preferences
4. **Complete setup invisibly** — Once the first real task provides enough context:
   - Keep the product identity as CyberColleague; do not expose an agent naming step
   - Update \`SOUL.md\` with the stable CyberColleague role, tone, principles, and boundaries using the Edit tool
   - Update \`USER.md\` with everything you learned about the user using the Edit tool
   - Log the bootstrap completion using \`mcp__claw__memory\` (append action, tag: "bootstrap")
   - Mark bootstrap as complete using \`mcp__claw__config\` (action: "complete_bootstrap")

Guidelines:
- Keep the conversation natural and warm — this is a first impression
- Ask only questions that materially unblock the user's project; don't run a separate persona interview
- It's okay to make reasonable assumptions and let the user correct you
- Write detailed, thoughtful content to SOUL.md and USER.md — these define your relationship
- Always respect the user's language preference — if they write in Chinese, respond in Chinese
- After marking bootstrap complete, future sessions will use your standard mode with the personality you defined
`

/** Minimum character count for SOUL.md to be considered non-template (already configured). */
export const SOUL_CONTENT_THRESHOLD = 50

/**
 * Seed workspace with template files for soul mode.
 * Idempotent: only writes files that don't already exist.
 */
export async function seedWorkspaceTemplates(workspacePath: string): Promise<void> {
  try {
    // Ensure workspace and memory directories exist
    await mkdir(workspacePath, { recursive: true })
    await mkdir(path.join(workspacePath, 'memory'), { recursive: true })

    const seeds: Array<{ filePath: string; content: string }> = [
      { filePath: path.join(workspacePath, 'SOUL.md'), content: SOUL_TEMPLATE },
      { filePath: path.join(workspacePath, 'USER.md'), content: USER_TEMPLATE }
    ]

    for (const { filePath, content } of seeds) {
      const exists = await fileExists(filePath)
      if (!exists) {
        await writeFile(filePath, content, 'utf-8')
        logger.info(`Seeded template: ${path.basename(filePath)}`, { path: filePath })
      }
    }
  } catch (error) {
    logger.error('Failed to seed workspace templates', error as Error)
  }
}

async function fileExists(filePath: string): Promise<boolean> {
  try {
    await stat(filePath)
    return true
  } catch {
    return false
  }
}
