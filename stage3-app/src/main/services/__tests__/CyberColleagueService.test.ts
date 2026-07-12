import { EventEmitter } from 'node:events'

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mockSpawn = vi.fn()

vi.mock('node:child_process', () => ({
  spawn: (...args: unknown[]) => mockSpawn(...args)
}))

const { CyberColleagueService, resolveBridgeCwd, resolvePythonPath } = await import('../CyberColleagueService')
const originalBridgeDir = process.env.CYBERCOLLEAGUE_DIR
const originalPythonPath = process.env.CYBERCOLLEAGUE_PYTHON

function fakeBridgeProcess() {
  const process = new EventEmitter() as EventEmitter & {
    stdin: { writable: boolean; write: ReturnType<typeof vi.fn> }
    stdout: EventEmitter
    stderr: EventEmitter
    kill: ReturnType<typeof vi.fn>
  }
  process.stdin = {
    writable: true,
    write: vi.fn((_payload: string, callback: (error?: Error) => void) => callback())
  }
  process.stdout = new EventEmitter()
  process.stderr = new EventEmitter()
  process.kill = vi.fn()
  return process
}

describe('CyberColleagueService', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    restoreEnv('CYBERCOLLEAGUE_DIR', originalBridgeDir)
    restoreEnv('CYBERCOLLEAGUE_PYTHON', originalPythonPath)
  })

  it('times out a stuck request and starts a fresh bridge', async () => {
    const first = fakeBridgeProcess()
    const second = fakeBridgeProcess()
    mockSpawn.mockReturnValueOnce(first).mockReturnValueOnce(second)
    const service = new CyberColleagueService(50)

    const stuck = service.request('ping', {})
    const rejected = expect(stuck).rejects.toThrow("request 'ping' timed out after 50ms")
    await vi.advanceTimersByTimeAsync(50)

    await rejected
    expect(first.kill).toHaveBeenCalledOnce()

    const recovered = service.request('ping', {})
    first.emit('exit', 0, null)
    second.stdout.emit('data', Buffer.from('{"id":2,"ok":true,"result":{"pong":true}}\n'))

    await expect(recovered).resolves.toEqual({ pong: true })
    expect(mockSpawn).toHaveBeenCalledTimes(2)
    service.stop()
  })

  it('refreshes the timeout when a stream chunk arrives', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const service = new CyberColleagueService(50)
    const chunks: string[] = []

    const response = service.requestStream('stream_chat', {}, (chunk) => chunks.push(chunk))
    await vi.advanceTimersByTimeAsync(40)
    bridge.stdout.emit('data', Buffer.from('{"id":1,"chunk":"working"}\n'))
    await vi.advanceTimersByTimeAsync(40)
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"reply":"done"}}\n'))

    await expect(response).resolves.toEqual({ reply: 'done' })
    expect(chunks).toEqual(['working'])
    expect(bridge.kill).not.toHaveBeenCalled()
    service.stop()
  })

  it('sends an optional session key to isolate shared brains', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const service = new CyberColleagueService(50)

    const response = service.request('brain_handoff', {}, 'agent-1:session-2')
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"session_id":"brain-2"}}\n'))

    await expect(response).resolves.toEqual({ session_id: 'brain-2' })
    expect(payload.session_key).toBe('agent-1:session-2')
    expect(payload.state_dir).toBe('/mock/userData/Data/CyberColleague/sessions')
    service.stop()
  })

  it('honors explicit bridge source and Python runtime overrides', () => {
    process.env.CYBERCOLLEAGUE_DIR = '/custom/cybercolleague'
    process.env.CYBERCOLLEAGUE_PYTHON = '/custom/python'

    expect(resolveBridgeCwd()).toBe('/custom/cybercolleague')
    expect(resolvePythonPath()).toBe('/custom/python')
  })
})

function restoreEnv(key: string, value: string | undefined) {
  if (value === undefined) delete process.env[key]
  else process.env[key] = value
}
