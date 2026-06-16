import { beforeEach, describe, expect, it, vi } from 'vitest'

const mockRequest = vi.fn()

vi.mock('@main/services/CyberColleagueService', () => ({
  cyberColleagueService: {
    request: mockRequest
  }
}))

const { default: CyberColleagueServer } = await import('../cybercolleague')
type CyberColleagueServerInstance = InstanceType<typeof CyberColleagueServer>

function createServer() {
  return new CyberColleagueServer()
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
  beforeEach(() => {
    vi.clearAllMocks()
    mockRequest.mockResolvedValue({ ok: true })
  })

  it('exposes shared brain tools', async () => {
    const server = createServer()

    const result = await listTools(server)
    const names = result.tools.map((tool: { name: string }) => tool.name)

    expect(names).toContain('brain_handoff')
    expect(names).toContain('brain_phase')
    expect(names).toContain('brain_memory')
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
})
