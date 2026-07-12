import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import os from 'node:os'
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
const originalEnvironment = {
  directory: process.env.CYBERCOLLEAGUE_DIR,
  python: process.env.CYBERCOLLEAGUE_PYTHON,
  state: process.env.CYBERCOLLEAGUE_STATE_DIR
}

describe('CyberColleagueService real bridge', () => {
  let service: CyberColleagueService | undefined
  let stateDirectory: string | undefined

  afterEach(() => {
    service?.stop()
    service = undefined
    if (stateDirectory) rmSync(stateDirectory, { recursive: true, force: true })
    stateDirectory = undefined
    restoreEnv('CYBERCOLLEAGUE_DIR', originalEnvironment.directory)
    restoreEnv('CYBERCOLLEAGUE_PYTHON', originalEnvironment.python)
    restoreEnv('CYBERCOLLEAGUE_STATE_DIR', originalEnvironment.state)
  })

  it.skipIf(!canRunBridge)('starts Python and isolates two desktop sessions', async () => {
    process.env.CYBERCOLLEAGUE_DIR = repositoryRoot
    process.env.CYBERCOLLEAGUE_PYTHON = pythonPath
    stateDirectory = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-state-'))
    process.env.CYBERCOLLEAGUE_STATE_DIR = stateDirectory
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

  it.skipIf(!canRunBridge)('restores a desktop session after the Python process restarts', async () => {
    process.env.CYBERCOLLEAGUE_DIR = repositoryRoot
    process.env.CYBERCOLLEAGUE_PYTHON = pythonPath
    stateDirectory = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-state-'))
    process.env.CYBERCOLLEAGUE_STATE_DIR = stateDirectory
    service = new CyberColleagueService(5_000)

    await service.request(
      'brain_memory',
      { text: 'Resume this fact after restart.', layer: 'working' },
      'agent:resume-test'
    )
    service.stop()
    service = new CyberColleagueService(5_000)

    const restored = (await service.request('brain_handoff', {}, 'agent:resume-test')) as {
      agent_context: string
    }
    expect(restored.agent_context).toContain('Resume this fact after restart.')
  })
})

function restoreEnv(key: string, value: string | undefined) {
  if (value === undefined) delete process.env[key]
  else process.env[key] = value
}
