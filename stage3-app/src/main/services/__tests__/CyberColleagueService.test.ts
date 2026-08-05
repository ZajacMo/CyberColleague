import { EventEmitter } from 'node:events'
import path from 'node:path'

import { session } from 'electron'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mockSpawn = vi.fn()

vi.mock('node:child_process', () => ({
  spawn: (...args: unknown[]) => mockSpawn(...args)
}))

vi.mock('../cybercolleague/ManagedExecutor', () => ({
  CyberColleagueManagedExecutor: class {
    execute = vi.fn()
  }
}))

const { CyberColleagueService, resolveBridgeCwd, resolveBridgeStateDir, resolvePythonPath } = await import(
  '../CyberColleagueService'
)
const originalBridgeDir = process.env.CYBERCOLLEAGUE_DIR
const originalBridgeExecutable = process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE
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
    CyberColleagueService.resetInstances()
    vi.clearAllMocks()
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    restoreEnv('CYBERCOLLEAGUE_DIR', originalBridgeDir)
    restoreEnv('CYBERCOLLEAGUE_BRIDGE_EXECUTABLE', originalBridgeExecutable)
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
    expect(payload.state_dir).toBe('/mock/feature.cybercolleague.state')
    service.stop()
  })

  it('uses the registered CyberColleague state directory', () => {
    expect(resolveBridgeStateDir()).toBe('/mock/feature.cybercolleague.state')
  })

  it('tests the same Electron desktop capture backend used by the colleague', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const desktopCapture = vi.fn().mockResolvedValue({
      path: '/mock/captures/screen.png',
      display_id: '1',
      width: 1728,
      height: 1117
    })
    const service = new CyberColleagueService(50, undefined, desktopCapture)

    const response = service.request('desktop_capture_test', undefined, 'desktop:primary')
    await Promise.resolve()
    await Promise.resolve()
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"captured":true,"items":[{"source":"screen"}]}}\n')
    )

    await expect(response).resolves.toEqual({
      captured: true,
      capture: {
        path: '/mock/captures/screen.png',
        display_id: '1',
        width: 1728,
        height: 1117
      },
      observation: { captured: true, items: [{ source: 'screen' }] },
      backend: 'electron_desktopCapturer'
    })
    expect(desktopCapture).toHaveBeenCalledWith('/mock/feature.cybercolleague.state')
    expect(payload).toMatchObject({
      method: 'ingest_desktop_capture',
      params: {
        path: '/mock/captures/screen.png',
        capture_dir: '/mock/feature.cybercolleague.state/conversation-captures',
        width: 1728,
        height: 1117
      },
      session_key: 'desktop:primary'
    })
    service.stop()
  })

  it('ingests the already-approved shared display frame instead of recapturing the desktop', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const sharedFrameSave = vi.fn().mockResolvedValue({
      path: '/mock/captures/shared-screen.jpg',
      display_id: 'shared-display-stream',
      width: 1920,
      height: 1080
    })
    const service = new CyberColleagueService(50, undefined, undefined, sharedFrameSave)
    const frame = {
      data_url: 'data:image/jpeg;base64,c2NyZWVu',
      width: 1920,
      height: 1080
    }

    const response = service.request('desktop_frame_ingest', frame, 'desktop:primary')
    await Promise.resolve()
    await Promise.resolve()
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"captured":true}}\n'))

    await expect(response).resolves.toMatchObject({
      captured: true,
      backend: 'shared_display_stream',
      capture: { path: '/mock/captures/shared-screen.jpg', width: 1920, height: 1080 }
    })
    expect(sharedFrameSave).toHaveBeenCalledWith('/mock/feature.cybercolleague.state', frame)
    expect(payload).toMatchObject({
      method: 'ingest_desktop_capture',
      params: {
        path: '/mock/captures/shared-screen.jpg',
        capture_dir: '/mock/feature.cybercolleague.state/conversation-captures',
        width: 1920,
        height: 1080
      }
    })
    service.stop()
  })

  it('uses the native macOS screen picker when the system provides it', async () => {
    const setDisplayMediaRequestHandler = vi.fn()
    Object.assign(session.defaultSession, { setDisplayMediaRequestHandler })
    const service = new CyberColleagueService(50)

    await service._doInit()

    expect(setDisplayMediaRequestHandler).toHaveBeenCalledWith(expect.any(Function), {
      useSystemPicker: process.platform === 'darwin'
    })
    await service._doStop()
  })

  it('honors explicit bridge source and Python runtime overrides', () => {
    process.env.CYBERCOLLEAGUE_DIR = '/custom/cybercolleague'
    process.env.CYBERCOLLEAGUE_PYTHON = '/custom/python'

    expect(resolveBridgeCwd()).toBe('/custom/cybercolleague')
    expect(resolvePythonPath()).toBe('/custom/python')
  })

  it('spawns a standalone bridge executable without Python module arguments', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE = path.join(process.cwd(), 'package.json')
    const service = new CyberColleagueService(50)

    const response = service.request('ping', {})
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"pong":true}}\n'))

    await expect(response).resolves.toEqual({ pong: true })
    expect(mockSpawn).toHaveBeenCalledWith(
      process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE,
      [],
      expect.objectContaining({
        cwd: process.cwd(),
        windowsHide: true
      })
    )
    service.stop()
  })

  it('stops the bridge when the application lifecycle stops the service', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const service = new CyberColleagueService(50)
    await service._doInit()

    const response = service.request('ping', {})
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"pong":true}}\n'))
    await response
    await service._doStop()

    expect(bridge.kill).toHaveBeenCalledOnce()
  })

  it('runs one managed execution for concurrent continue requests and returns the shared handoff', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    let finishExecution!: (value: string) => void
    const managedExecutor = {
      execute: vi.fn(
        () =>
          new Promise<string>((resolve) => {
            finishExecution = resolve
          })
      )
    }
    const service = new CyberColleagueService(50, managedExecutor)

    const first = service.execute('继续推进当前任务。')
    const second = service.execute('继续推进当前任务。')
    expect(managedExecutor.execute).toHaveBeenCalledOnce()

    finishExecution('已完成检查。')
    await Promise.resolve()
    await Promise.resolve()
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":1,"ok":true,"result":{"session_id":"brain-1","goal":"交付测试版","task_status":"VERIFYING"}}\n'
      )
    )

    await expect(first).resolves.toEqual({
      reply: '已完成检查。',
      handoff: {
        session_id: 'brain-1',
        goal: '交付测试版',
        task_status: 'VERIFYING'
      }
    })
    await expect(second).resolves.toEqual({
      reply: '已完成检查。',
      handoff: {
        session_id: 'brain-1',
        goal: '交付测试版',
        task_status: 'VERIFYING'
      }
    })
    service.stop()
  })
})

function restoreEnv(key: string, value: string | undefined) {
  if (value === undefined) delete process.env[key]
  else process.env[key] = value
}
