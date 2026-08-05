import { readdir, readFile, stat } from 'node:fs/promises'
import { homedir } from 'node:os'
import path from 'node:path'

import { loggerService } from '@logger'

import { getPrimaryAgentWorkspace } from './cybercolleagueWorkspace'

const logger = loggerService.withContext('MCPServer:CyberColleagueLongTermMemory')

type JournalEntry = {
  ts: string
  tags?: string[]
  text: string
}

export type LongTermMemoryRecallInput = {
  query?: string
  tag?: string
  limit?: number
}

export type LongTermMemoryRecallResult = {
  recalled: boolean
  workspace: string
  hermes_memory_dir: string
  fact_found: boolean
  hermes_memory_found: boolean
  hermes_user_found: boolean
  journal_count: number
  query: string
  tag: string
  text: string
  message?: string
}

export async function recallWorkspaceLongTermMemory(
  agentId: string | undefined,
  input: LongTermMemoryRecallInput
): Promise<LongTermMemoryRecallResult> {
  const workspace = await getPrimaryAgentWorkspace(agentId)
  const memoryDir = path.join(workspace, 'memory')
  const hermesMemoryDir = resolveHermesMemoryDir()
  const factPath = await resolveFileCI(memoryDir, 'FACT.md')
  const journalPath = await resolveFileCI(memoryDir, 'JOURNAL.jsonl')
  const hermesMemoryPath = await resolveFileCI(hermesMemoryDir, 'MEMORY.md')
  const hermesUserPath = await resolveFileCI(hermesMemoryDir, 'USER.md')
  const query = input.query ?? ''
  const tag = input.tag ?? ''
  const limit = Math.max(1, input.limit ?? 5)

  const fact = await readOptionalFile(factPath)
  const hermesMemory = await readOptionalFile(hermesMemoryPath)
  const hermesUser = await readOptionalFile(hermesUserPath)
  const journalEntries = await readJournalEntries(journalPath, { query, tag, limit })
  const text = buildLongTermRecallText({ fact, hermesMemory, hermesUser, journalEntries, query, tag })

  return {
    recalled: Boolean(text),
    workspace,
    hermes_memory_dir: hermesMemoryDir,
    fact_found: Boolean(fact),
    hermes_memory_found: Boolean(hermesMemory),
    hermes_user_found: Boolean(hermesUser),
    journal_count: journalEntries.length,
    query,
    tag,
    text,
    message: text ? undefined : 'No long-term memory matched.'
  }
}

function resolveHermesMemoryDir(): string {
  return process.env.CYBERCOLLEAGUE_HERMES_MEMORY_DIR || path.join(homedir(), '.hermes', 'memories')
}

async function resolveFileCI(dir: string, name: string): Promise<string> {
  const exact = path.join(dir, name)
  try {
    await stat(exact)
    return exact
  } catch {
    // exact match not found, try case-insensitive
  }

  try {
    const entries = await readdir(dir)
    const target = name.toLowerCase()
    const match = entries.find((entry) => entry.toLowerCase() === target)
    return match ? path.join(dir, match) : exact
  } catch {
    return exact
  }
}

async function readOptionalFile(filePath: string): Promise<string> {
  try {
    return (await readFile(filePath, 'utf-8')).trim()
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return ''
    throw error
  }
}

async function readJournalEntries(
  journalPath: string,
  opts: { query: string; tag: string; limit: number }
): Promise<JournalEntry[]> {
  const content = await readOptionalFile(journalPath)
  if (!content) return []

  const query = opts.query.toLowerCase()
  const tag = opts.tag.toLowerCase()
  const matches: JournalEntry[] = []
  for (const line of content.split('\n')) {
    if (!line.trim()) continue
    try {
      const entry = JSON.parse(line) as JournalEntry
      if (tag && !entry.tags?.some((entryTag) => entryTag.toLowerCase() === tag)) continue
      if (query && !entry.text.toLowerCase().includes(query)) continue
      matches.push(entry)
    } catch {
      logger.warn('Skipping corrupted journal line during CyberColleague recall', {
        journalPath,
        line: line.slice(0, 100)
      })
    }
  }
  return matches.slice(-opts.limit).reverse()
}

function buildLongTermRecallText(opts: {
  fact: string
  hermesMemory: string
  hermesUser: string
  journalEntries: JournalEntry[]
  query: string
  tag: string
}): string {
  const parts: string[] = []
  if (opts.fact) {
    parts.push(`FACT.md:\n${opts.fact}`)
  }
  if (opts.hermesMemory) {
    parts.push(`Hermes MEMORY.md:\n${opts.hermesMemory}`)
  }
  if (opts.hermesUser) {
    parts.push(`Hermes USER.md:\n${opts.hermesUser}`)
  }
  if (opts.journalEntries.length > 0) {
    const entries = opts.journalEntries.map((entry) => {
      const tags = entry.tags?.length ? ` [${entry.tags.join(', ')}]` : ''
      return `- ${entry.ts}${tags}: ${entry.text}`
    })
    parts.push(
      `JOURNAL matches${opts.query ? ` for "${opts.query}"` : ''}${opts.tag ? ` tagged "${opts.tag}"` : ''}:\n${entries.join('\n')}`
    )
  }
  return parts.join('\n\n')
}
