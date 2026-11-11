import path from 'node:path'

import { beforeEach, describe, expect, it, vi } from 'vitest'

const mockGetAgent = vi.fn()
const mockRequest = vi.fn()
const mockReadFile = vi.fn()
const mockReaddir = vi.fn()
const mockStat = vi.fn()
const mockRealpath = vi.fn()
const mockCapturePrimaryDesktop = vi.fn()
const mockCheckReadiness = vi.fn()

vi.mock('@application', () => ({
  application: {
    get: (name: string) => {
      if (name === 'CyberColleagueService') return { request: mockRequest }
      throw new Error(`Unexpected service: ${name}`)
    }
  }
}))

vi.mock('node:fs/promises', () => ({
  readFile: (...args: unknown[]) => mockReadFile(...args),
  readdir: (...args: unknown[]) => mockReaddir(...args),
  realpath: (...args: unknown[]) => mockRealpath(...args),
  stat: (...args: unknown[]) => mockStat(...args)
}))

vi.mock('@data/services/AgentService', () => ({
  agentService: {
    getAgent: mockGetAgent
  }
}))

vi.mock('@main/services/CyberColleagueService', () => ({
  resolveBridgeCwd: () => '/repo/CyberColleague',
  resolveBridgeStateDir: () => '/user-data/CyberColleague/sessions',
  resolvePythonPath: () => '/repo/CyberColleague/.venv/bin/python'
}))

vi.mock('../cybercolleagueScreenCapture', () => ({
  capturePrimaryDesktop: (...args: unknown[]) => mockCapturePrimaryDesktop(...args)
}))

vi.mock('../cybercolleagueReadiness', () => ({
  checkCyberColleagueReadiness: (...args: unknown[]) => mockCheckReadiness(...args)
}))

const { default: CyberColleagueServer } = await import('../cybercolleague')
type CyberColleagueServerInstance = InstanceType<typeof CyberColleagueServer>

function createServer(agentId?: string, sessionId?: string, sessionKeyOverride?: string) {
  return new CyberColleagueServer(agentId, sessionId, sessionKeyOverride)
}

async function callTool(server: CyberColleagueServerInstance, name: string, args: Record<string, unknown> = {}) {
  const handlers = (server.mcpServer.server as any)._requestHandlers
  const callToolHandler = handlers?.get('tools/call')
  if (!callToolHandler) {
    throw new Error('No tools/call handler registered')
  }
  return callToolHandler({ method: 'tools/call', params: { name, arguments: args } }, {})
}

async function listTools(server: CyberColleagueServerInstance) {
  const handlers = (server.mcpServer.server as any)._requestHandlers
  const listHandler = handlers?.get('tools/list')
  if (!listHandler) {
    throw new Error('No tools/list handler registered')
  }
  return listHandler({ method: 'tools/list', params: {} }, {})
}

describe('CyberColleagueServer', () => {
  const workspace = path.resolve('/workspace/test')
  const agentWithWorkspace = { accessiblePaths: [workspace] }

  beforeEach(() => {
    vi.clearAllMocks()
    mockGetAgent.mockResolvedValue(agentWithWorkspace)
    mockRequest.mockResolvedValue({ ok: true })
    mockReadFile.mockRejectedValue(Object.assign(new Error('ENOENT'), { code: 'ENOENT' }))
    mockReaddir.mockRejectedValue(Object.assign(new Error('ENOENT'), { code: 'ENOENT' }))
    mockStat.mockResolvedValue({ mtimeMs: 1000 })
    mockRealpath.mockImplementation((value: string) => Promise.resolve(value))
    mockCapturePrimaryDesktop.mockResolvedValue({
      path: '/workspace/test/.cybercolleague/captures/desktop/current.png',
      display_id: '1',
      width: 1920,
      height: 1080
    })
    mockCheckReadiness.mockResolvedValue({ ready: true, blocking_checks: [] })
  })

  it('can join the persistent desktop task brain from an agent session', async () => {
    const server = createServer('agent_1', 'session_1', 'desktop:primary')

    await callTool(server, 'brain_start', { goal: 'Ship the desktop test release' })

    expect(mockRequest).toHaveBeenCalledWith(
      'brain_start',
      { goal: 'Ship the desktop test release' },
      'desktop:primary'
    )
  })

  it('exposes shared brain tools', async () => {
    const server = createServer()

    const result = await listTools(server)
    const names = result.tools.map((tool: { name: string }) => tool.name)

    expect(names).toContain('health_check')
    expect(names).toContain('readiness_check')
    expect(names).toContain('collaboration_tick')
    expect(names).toContain('brain_start')
    expect(names).toContain('answer_checklist')
    expect(names).toContain('observe_context')
    expect(names).toContain('capture_screen')
    expect(names).toContain('plan_update')
    expect(names).toContain('execution_update')
    expect(names).toContain('review_update')
    expect(names).toContain('brain_handoff')
    expect(names).toContain('brain_phase')
    expect(names).toContain('brain_memory')
    expect(names).toContain('brain_recall_long_term')
  })

  it('checks complete product readiness for the current agent workspace', async () => {
    const server = createServer('agent_1')
    mockRequest.mockResolvedValue({ pong: true })

    const result = await callTool(server, 'readiness_check')

    expect(mockRequest).toHaveBeenCalledWith('ping', {}, 'agent_1')
    expect(mockCheckReadiness).toHaveBeenCalledWith({
      cwd: '/repo/CyberColleague',
      pythonPath: '/repo/CyberColleague/.venv/bin/python',
      stateDir: '/user-data/CyberColleague/sessions',
      workspace,
      ping: { pong: true }
    })
    expect(result.content[0].text).toContain('"ready": true')
  })

  it('asks the bridge for one authoritative collaboration action', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({
      action: 'plan_task',
      next_tool: 'plan_update',
      should_ask_user: false
    })

    const result = await callTool(server, 'collaboration_tick', {
      user_message: 'Look at the current work.',
      action_dimension: 'routine_local'
    })

    expect(mockRequest).toHaveBeenCalledWith('collaboration_tick', {
      user_message: 'Look at the current work.',
      action_dimension: 'routine_local'
    })
    expect(result.content[0].text).toContain('plan_task')
    expect(result.content[0].text).toContain('plan_update')
  })

  it('captures and records the desktop when the coordinator needs observation', async () => {
    const server = createServer('agent_1')
    mockRequest
      .mockResolvedValueOnce({ action: 'observe_context', next_tool: 'capture_screen' })
      .mockResolvedValueOnce({ item: { id: 'screen-1', source: 'screen' } })
      .mockResolvedValueOnce({ action: 'study_material', next_tool: 'study_material' })

    const result = await callTool(server, 'collaboration_tick', {
      user_message: 'Look at this window.'
    })

    expect(mockCapturePrimaryDesktop).toHaveBeenCalledWith(workspace)
    expect(mockRequest).toHaveBeenNthCalledWith(
      2,
      'observe_context',
      expect.objectContaining({ source: 'screen', role: 'current_state' }),
      'agent_1'
    )
    expect(mockRequest).toHaveBeenNthCalledWith(
      3,
      'collaboration_tick',
      { user_message: '', action_dimension: '' },
      'agent_1'
    )
    expect(result.content[0].text).toContain('study_material')
    expect(result.content[0].text).toContain('screen-1')
  })

  it('checks Python bridge health with diagnostics', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({ pong: true })

    const result = await callTool(server, 'health_check')

    expect(mockRequest).toHaveBeenCalledWith('ping', {})
    expect(result.content[0].text).toContain('"ok": true')
    expect(result.content[0].text).toContain('/repo/CyberColleague/.venv/bin/python')
    expect(result.content[0].text).toContain('electron_desktopCapturer')
    expect(result.content[0].text).toContain('/user-data/CyberColleague/sessions')
  })

  it('starts the shared brain through the Python bridge', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({
      goal: 'Build the shared brain MVP',
      current_phase: 'quick_intake',
      progress: { filled: 0, total: 2 },
      memory_by_layer: {
        working: [],
        context: []
      }
    })

    const result = await callTool(server, 'brain_start', {
      goal: 'Build the shared brain MVP'
    })

    expect(mockRequest).toHaveBeenCalledWith('brain_start', {
      goal: 'Build the shared brain MVP'
    })
    expect(result.content[0].text).toContain('Brain phase: quick_intake')
    expect(result.content[0].text).toContain('Checklist progress: known 0 / missing 2 / total 2')
  })

  it('dispatches brain memory to the Python bridge', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({
      item: {
        id: 'ctx1',
        title: 'Execution contract',
        content: 'Use shared brain handoff.',
        memory_layer: 'execution',
        brain_phase: 'execution'
      }
    })

    const result = await callTool(server, 'brain_memory', {
      text: 'Use shared brain handoff.',
      layer: 'execution',
      phase: 'execution',
      title: 'Execution contract',
      pinned: false
    })

    expect(mockRequest).toHaveBeenCalledWith('brain_memory', {
      text: 'Use shared brain handoff.',
      layer: 'execution',
      phase: 'execution',
      title: 'Execution contract',
      role: '',
      source: '',
      importance: '',
      pinned: false
    })
    expect(result.content[0].text).toContain('Raw JSON')
    expect(result.content[0].text).toContain('Execution contract')
  })

  it('writes a confirmed fact to one visible checklist slot', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({ progress: { filled: 2, total: 6 } })

    await callTool(server, 'answer_checklist', {
      slot_key: 'constraint',
      text: 'Ask before any paid experiment.'
    })

    expect(mockRequest).toHaveBeenCalledWith('answer_checklist', {
      slot_key: 'constraint',
      text: 'Ask before any paid experiment.'
    })
  })

  it('records observed work context with provenance', async () => {
    const server = createServer('agent_1')
    mockRequest.mockResolvedValue({
      item: {
        id: 'ctx-pdf',
        source: 'pdf',
        title: 'Experiment results',
        uri_or_path: '/workspace/test/results.pdf'
      }
    })

    const result = await callTool(server, 'observe_context', {
      title: 'Experiment results',
      uri_or_path: '/workspace/test/results.pdf',
      content: 'The user opened the current research results.',
      mime_type: 'application/pdf',
      importance: 'high',
      pinned: true
    })

    expect(mockRequest).toHaveBeenCalledWith(
      'observe_context',
      {
        content: 'The user opened the current research results.',
        title: 'Experiment results',
        uri_or_path: path.join(workspace, 'results.pdf'),
        source: '',
        mime_type: 'application/pdf',
        role: '',
        importance: 'high',
        pinned: true
      },
      'agent_1'
    )
    expect(result.content[0].text).toContain('Experiment results')
    expect(result.content[0].text).toContain('/workspace/test/results.pdf')
  })

  it('rejects local context outside the agent workspace', async () => {
    const server = createServer('agent_1')

    const result = await callTool(server, 'observe_context', {
      title: 'Private file',
      uri_or_path: '/private/secret.txt'
    })

    expect(result.isError).toBe(true)
    expect(result.content[0].text).toContain('outside the agent accessible workspaces')
    expect(mockRequest).not.toHaveBeenCalled()
  })

  it('resolves relative context paths from the primary agent workspace', async () => {
    const server = createServer('agent_1')

    await callTool(server, 'observe_context', {
      title: 'Relative report',
      uri_or_path: 'results/report.pdf'
    })

    expect(mockRequest).toHaveBeenCalledWith(
      'observe_context',
      expect.objectContaining({ uri_or_path: path.join(workspace, 'results', 'report.pdf') }),
      'agent_1'
    )
  })

  it('allows web context without local workspace access', async () => {
    const server = createServer()

    await callTool(server, 'observe_context', {
      title: 'Reference website',
      uri_or_path: 'https://example.com/research?q=baseline'
    })

    expect(mockGetAgent).not.toHaveBeenCalled()
    expect(mockRequest).toHaveBeenCalledWith(
      'observe_context',
      expect.objectContaining({ uri_or_path: 'https://example.com/research?q=baseline' })
    )
  })

  it('captures the current desktop through Electron and records it in the bridge', async () => {
    const server = createServer('agent_1')
    mockRequest.mockResolvedValue({
      item: {
        source: 'screen',
        uri_or_path: '/workspace/test/.cybercolleague/captures/desktop/current.png'
      }
    })

    const result = await callTool(server, 'capture_screen')

    expect(mockCapturePrimaryDesktop).toHaveBeenCalledWith(workspace)
    expect(mockRequest).toHaveBeenCalledWith(
      'observe_context',
      {
        content: 'CyberColleague captured the primary desktop (1920x1080).',
        title: 'Current desktop',
        uri_or_path: '/workspace/test/.cybercolleague/captures/desktop/current.png',
        source: 'screen',
        mime_type: 'image/png',
        role: 'current_state',
        importance: 'high',
        pinned: false
      },
      'agent_1'
    )
    expect(result.content[0].text).toContain('/workspace/test/.cybercolleague/captures/desktop/current.png')
  })

  it('records structured execution lifecycle updates', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({
      task_status: 'VERIFYING',
      event: { event_type: 'tool_result_recorded' }
    })

    const result = await callTool(server, 'execution_update', {
      kind: 'tool_succeeded',
      summary: 'Tests passed',
      tool_name: 'pytest',
      details: '344 passed',
      evidence: 'test output',
      correlation_id: 'test-1'
    })

    expect(mockRequest).toHaveBeenCalledWith('execution_update', {
      kind: 'tool_succeeded',
      summary: 'Tests passed',
      tool_name: 'pytest',
      details: '344 passed',
      evidence: 'test output',
      correlation_id: 'test-1',
      completed_step: ''
    })
    expect(result.content[0].text).toContain('Task status: VERIFYING')
  })

  it('records concrete plans and user review decisions', async () => {
    const server = createServer('agent_1')

    await callTool(server, 'plan_update', {
      steps: ['Run baseline', 'Write report']
    })
    await callTool(server, 'review_update', {
      summary: 'Add an error analysis section.',
      decision: 'changes_requested',
      next_step: 'Add error analysis'
    })

    expect(mockRequest).toHaveBeenNthCalledWith(
      1,
      'plan_update',
      { steps: ['Run baseline', 'Write report'] },
      'agent_1'
    )
    expect(mockRequest).toHaveBeenNthCalledWith(
      2,
      'review_update',
      {
        summary: 'Add an error analysis section.',
        decision: 'changes_requested',
        next_step: 'Add error analysis'
      },
      'agent_1'
    )
  })

  it('formats brain handoff summaries', async () => {
    const server = createServer()
    mockRequest.mockResolvedValue({
      session_id: 'brain1',
      current_phase: 'execution',
      memory_by_layer: {
        working: [{ id: 'w1' }],
        research: [{ id: 'r1' }, { id: 'r2' }],
        execution: []
      }
    })

    const result = await callTool(server, 'brain_handoff')

    expect(mockRequest).toHaveBeenCalledWith('brain_handoff', {})
    expect(result.content[0].text).toContain('Brain phase: execution')
    expect(result.content[0].text).toContain('- working: 1')
    expect(result.content[0].text).toContain('- research: 2')
  })

  it('recalls workspace long-term memory into the shared brain', async () => {
    const journal = [
      '{"ts":"2026-06-01T00:00:00Z","tags":["project"],"text":"Use Cherry agent-memory as the shared brain long-term layer."}',
      '{"ts":"2026-06-02T00:00:00Z","tags":["other"],"text":"Unrelated note."}'
    ].join('\n')
    mockReadFile.mockImplementation((filePath: string) => {
      if (filePath === path.join(workspace, 'memory', 'FACT.md')) {
        return Promise.resolve('CyberColleague should use one shared brain.')
      }
      if (filePath === path.join(workspace, 'memory', 'JOURNAL.jsonl')) {
        return Promise.resolve(journal)
      }
      return Promise.reject(Object.assign(new Error('ENOENT'), { code: 'ENOENT' }))
    })
    mockRequest.mockResolvedValue({
      item: {
        id: 'ctx1',
        memory_layer: 'long_term'
      }
    })

    const server = createServer('agent_1')
    const result = await callTool(server, 'brain_recall_long_term', {
      query: 'shared brain',
      limit: 1
    })

    expect(mockGetAgent).toHaveBeenCalledWith('agent_1')
    expect(mockRequest).toHaveBeenCalledWith(
      'brain_memory',
      {
        text: expect.stringContaining('FACT.md:'),
        layer: 'long_term',
        phase: 'deep_research',
        title: 'Workspace long-term memory recall',
        role: 'background',
        source: 'workspace-memory',
        importance: 'high',
        pinned: true
      },
      'agent_1'
    )
    const payload = mockRequest.mock.calls[0][1]
    expect(payload.text).toContain('CyberColleague should use one shared brain.')
    expect(payload.text).toContain('Use Cherry agent-memory as the shared brain long-term layer.')
    expect(result.content[0].text).toContain('Long-term recall: matched')
  })

  it('recalls Hermes built-in memory into the shared brain when available', async () => {
    mockReadFile.mockImplementation((filePath: string) => {
      if (path.basename(filePath) === 'MEMORY.md') {
        return Promise.resolve('User prefers one shared brain across phases.')
      }
      if (path.basename(filePath) === 'USER.md') {
        return Promise.resolve('User expects concise Chinese progress updates.')
      }
      return Promise.reject(Object.assign(new Error('ENOENT'), { code: 'ENOENT' }))
    })
    mockRequest.mockResolvedValue({
      item: {
        id: 'ctx-hermes',
        memory_layer: 'long_term'
      }
    })

    const server = createServer('agent_1')
    const result = await callTool(server, 'brain_recall_long_term')

    expect(mockRequest).toHaveBeenCalledWith(
      'brain_memory',
      {
        text: expect.stringContaining('Hermes MEMORY.md:'),
        layer: 'long_term',
        phase: 'deep_research',
        title: 'Hermes long-term memory recall',
        role: 'background',
        source: 'hermes-memory',
        importance: 'high',
        pinned: true
      },
      'agent_1'
    )
    const payload = mockRequest.mock.calls[0][1]
    expect(payload.text).toContain('User prefers one shared brain across phases.')
    expect(payload.text).toContain('User expects concise Chinese progress updates.')
    expect(result.content[0].text).toContain('"hermes_memory_found": true')
    expect(result.content[0].text).toContain('"hermes_user_found": true')
  })

  it('requires an agent id for long-term recall', async () => {
    const server = createServer()
    const result = await callTool(server, 'brain_recall_long_term')

    expect(result.isError).toBe(true)
    expect(result.content[0].text).toContain('requires an agent id')
  })
})
