import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'

import { afterEach, beforeEach, describe, expect, it } from 'vitest'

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
  state: process.env.CYBERCOLLEAGUE_STATE_DIR,
  disableLlm: process.env.CYBERCOLLEAGUE_DISABLE_LLM
}

describe('CyberColleagueService real bridge', () => {
  let service: CyberColleagueService | undefined
  let stateDirectory: string | undefined

  beforeEach(() => {
    CyberColleagueService.resetInstances()
  })

  afterEach(() => {
    service?.stop()
    service = undefined
    if (stateDirectory) rmSync(stateDirectory, { recursive: true, force: true })
    stateDirectory = undefined
    restoreEnv('CYBERCOLLEAGUE_DIR', originalEnvironment.directory)
    restoreEnv('CYBERCOLLEAGUE_PYTHON', originalEnvironment.python)
    restoreEnv('CYBERCOLLEAGUE_STATE_DIR', originalEnvironment.state)
    restoreEnv('CYBERCOLLEAGUE_DISABLE_LLM', originalEnvironment.disableLlm)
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
    CyberColleagueService.resetInstances()
    service = new CyberColleagueService(5_000)

    const restored = (await service.request('brain_handoff', {}, 'agent:resume-test')) as {
      agent_context: string
    }
    expect(restored.agent_context).toContain('Resume this fact after restart.')
  })

  it.skipIf(!canRunBridge)('resumes the coordinated loop and reaches verified delivery after restart', async () => {
    process.env.CYBERCOLLEAGUE_DIR = repositoryRoot
    process.env.CYBERCOLLEAGUE_PYTHON = pythonPath
    stateDirectory = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-state-'))
    process.env.CYBERCOLLEAGUE_STATE_DIR = stateDirectory
    process.env.CYBERCOLLEAGUE_DISABLE_LLM = 'true'
    const materialPath = path.join(stateDirectory, 'research-plan.txt')
    writeFileSync(materialPath, 'Run the baseline and report top-1 accuracy above 90%.', 'utf8')
    const sessionKey = 'agent:coordinated-resume'
    service = new CyberColleagueService(5_000)

    await service.request('brain_start', { goal: 'Complete the baseline research experiment' }, sessionKey)
    await service.request(
      'observe_context',
      {
        content: 'The current research plan and acceptance metric.',
        title: 'Research plan',
        uri_or_path: materialPath,
        source: 'document',
        role: 'current_state',
        importance: 'high',
        pinned: true
      },
      sessionKey
    )
    await service.request('study_materials', {}, sessionKey)

    let directive = (await service.request('collaboration_tick', {}, sessionKey)) as CollaborationDirective
    for (let index = 0; directive.action === 'ask_user' && index < 5; index += 1) {
      directive = (await service.request(
        'collaboration_tick',
        { user_message: `Answer ${index + 1}: use the supplied plan and local workspace.` },
        sessionKey
      )) as CollaborationDirective
    }
    expect(directive.action).toBe('plan_task')

    await service.request('plan_update', { steps: ['Run and verify the baseline'] }, sessionKey)
    service.stop()
    CyberColleagueService.resetInstances()
    service = new CyberColleagueService(5_000)

    directive = (await service.request('collaboration_tick', {}, sessionKey)) as CollaborationDirective
    expect(directive.action).toBe('execute_step')
    expect(directive.target).toBe('Run and verify the baseline')

    await service.request(
      'automatic_execution_update',
      {
        kind: 'tool_started',
        summary: 'Run Bash',
        tool_name: 'Bash',
        correlation_id: 'tool-baseline'
      },
      sessionKey
    )
    await service.request(
      'automatic_execution_update',
      {
        kind: 'tool_succeeded',
        summary: 'Bash completed',
        tool_name: 'Bash',
        details: 'accuracy=0.91',
        correlation_id: 'tool-baseline'
      },
      sessionKey
    )
    directive = (await service.request('collaboration_tick', {}, sessionKey)) as CollaborationDirective
    expect(directive.action).toBe('verify_result')

    await service.request(
      'execution_update',
      {
        kind: 'verification_passed',
        summary: 'Checked result file and top-1 accuracy',
        evidence: 'accuracy=0.91',
        completed_step: 'Run and verify the baseline'
      },
      sessionKey
    )
    directive = (await service.request('collaboration_tick', {}, sessionKey)) as CollaborationDirective
    expect(directive.action).toBe('deliver_result')

    await service.request(
      'execution_update',
      {
        kind: 'delivered',
        summary: 'Delivered the verified baseline result',
        details: 'accuracy=0.91'
      },
      sessionKey
    )
    directive = (await service.request('collaboration_tick', {}, sessionKey)) as CollaborationDirective
    expect(directive.action).toBe('complete')
    expect(directive.task_status).toBe('DELIVERED')
  })
})

type CollaborationDirective = {
  action: string
  target: string
  task_status: string
}

function restoreEnv(key: string, value: string | undefined) {
  if (value === undefined) delete process.env[key]
  else process.env[key] = value
}
