import { existsSync } from 'node:fs'
import path from 'node:path'

import { afterEach, describe, expect, it } from 'vitest'

import { CyberColleagueService } from '../CyberColleagueService'

const repositoryRoot = path.resolve(process.cwd(), '..')
const pythonPath = path.join(
  repositoryRoot,
  '.venv',
  process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'
)
const canRunBridge = existsSync(pythonPath)

describe('CyberColleagueService real bridge', () => {
  let service: CyberColleagueService | undefined

  afterEach(() => {
    service?.stop()
    service = undefined
    delete process.env.CYBERCOLLEAGUE_DIR
    delete process.env.CYBERCOLLEAGUE_PYTHON
  })

  it.skipIf(!canRunBridge)('starts Python and isolates two desktop sessions', async () => {
    process.env.CYBERCOLLEAGUE_DIR = repositoryRoot
    process.env.CYBERCOLLEAGUE_PYTHON = pythonPath
    service = new CyberColleagueService(5_000)

    await expect(service.request('ping', {}, 'agent:test-a')).resolves.toEqual({ pong: true })
    await service.request('brain_memory', { text: 'Only session A knows this fact.', layer: 'context' }, 'agent:test-a')

    const sessionA = (await service.request('brain_handoff', {}, 'agent:test-a')) as {
      agent_context: string
    }
    const sessionB = (await service.request('brain_handoff', {}, 'agent:test-b')) as {
      agent_context: string
    }

    expect(sessionA.agent_context).toContain('Only session A knows this fact.')
    expect(sessionB.agent_context).not.toContain('Only session A knows this fact.')
  })
})
