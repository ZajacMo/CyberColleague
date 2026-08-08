import { EventEmitter } from 'node:events'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

import { desktopCapturer, screen, session } from 'electron'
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

const {
  CyberColleagueService,
  resolveBridgeCwd,
  resolveBridgeStateDir,
  resolveBundledWhisperModel,
  resolvePythonPath,
  saveSharedMicrophoneAudio
} = await import('../CyberColleagueService')
const originalBridgeDir = process.env.CYBERCOLLEAGUE_DIR
const originalBridgeExecutable = process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE
const originalPythonPath = process.env.CYBERCOLLEAGUE_PYTHON
const originalWhisperModel = process.env.CYBERCOLLEAGUE_WHISPER_MODEL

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
    restoreEnv('CYBERCOLLEAGUE_WHISPER_MODEL', originalWhisperModel)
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

  it('refreshes the timeout when a bridge stream chunk arrives', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const service = new CyberColleagueService(50)
    const chunks: string[] = []

    const response = service.requestStream('test_stream', {}, (chunk) => chunks.push(chunk))
    await vi.advanceTimersByTimeAsync(40)
    bridge.stdout.emit('data', Buffer.from('{"id":1,"chunk":"working"}\n'))
    await vi.advanceTimersByTimeAsync(40)
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"reply":"done"}}\n'))

    await expect(response).resolves.toEqual({ reply: 'done' })
    expect(chunks).toEqual(['working'])
    expect(bridge.kill).not.toHaveBeenCalled()
    service.stop()
  })

  it('allows local speech recognition to finish its first model warm-up', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const service = new CyberColleagueService(50)

    const response = service.request('voice_capture_start', { source: 'renderer' })
    const rejected = expect(response).rejects.toThrow("request 'voice_capture_start' timed out after 120000ms")
    await vi.advanceTimersByTimeAsync(119_999)
    expect(bridge.kill).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)

    await rejected
    expect(bridge.kill).toHaveBeenCalledOnce()
    service.stop()
  })

  it('routes visible colleague chat through the managed model and persists the real reply', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn().mockResolvedValue('我看到了方法图，先确认实验目标。') }
    const service = new CyberColleagueService(5_000, managedExecutor)
    const chunks: string[] = []

    const response = service.requestStream(
      'stream_chat',
      { text: '请读取我正在看的论文' },
      (chunk) => chunks.push(chunk),
      'desktop:primary'
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledOnce())
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"reply":"我看到了方法图，先确认实验目标。"}}\n')
    )

    await expect(response).resolves.toEqual({ reply: '我看到了方法图，先确认实验目标。' })
    expect(managedExecutor.execute).toHaveBeenCalledWith('请读取我正在看的论文')
    expect(chunks).toEqual(['我看到了方法图，先确认实验目标。'])
    expect(payload).toMatchObject({
      method: 'managed_chat_record',
      params: { text: '请读取我正在看的论文', reply: '我看到了方法图，先确认实验目标。' },
      session_key: 'desktop:primary'
    })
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

  it('saves Electron microphone chunks and sends only their local path to the bridge', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const microphoneAudioSave = vi.fn().mockResolvedValue({
      path: '/mock/voice/chunk.webm',
      mime_type: 'audio/webm;codecs=opus',
      bytes: 128
    })
    const service = new CyberColleagueService(50, undefined, undefined, undefined, microphoneAudioSave)
    const audio = {
      data_url: 'data:audio/webm;codecs=opus;base64,YXVkaW8=',
      mime_type: 'audio/webm;codecs=opus',
      capture_id: 'frame-1'
    }

    const response = service.request('voice_capture_chunk', audio, 'desktop:primary')
    await Promise.resolve()
    await Promise.resolve()
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"segments":["中英双语说明"],"segments_ingested":1}}\n')
    )

    await expect(response).resolves.toEqual({ segments: ['中英双语说明'], segments_ingested: 1 })
    expect(microphoneAudioSave).toHaveBeenCalledWith('/mock/feature.cybercolleague.state', audio)
    expect(payload).toMatchObject({
      method: 'voice_capture_chunk',
      params: {
        path: '/mock/voice/chunk.webm',
        mime_type: 'audio/webm;codecs=opus',
        bytes: 128,
        source: 'renderer',
        capture_id: 'frame-1'
      },
      session_key: 'desktop:primary'
    })
    expect(payload.params).not.toHaveProperty('data_url')
    service.stop()
  })

  it('stores Silero speech segments with their real WAV extension', async () => {
    vi.useRealTimers()
    const workspace = mkdtempSync(path.join(tmpdir(), 'cybercolleague-voice-'))

    try {
      const saved = await saveSharedMicrophoneAudio(workspace, {
        data_url: 'data:audio/wav;base64,UklGRg==',
        mime_type: 'audio/wav',
        capture_id: 'frame-1'
      })

      expect(saved.path).toMatch(/\.wav$/)
      expect(saved.mime_type).toBe('audio/wav')
      expect(saved.bytes).toBe(4)
    } finally {
      rmSync(workspace, { force: true, recursive: true })
      vi.useFakeTimers()
    }
  })

  it('shares the primary display through a stable Electron source', async () => {
    const setDisplayMediaRequestHandler = vi.fn()
    Object.assign(session.defaultSession, { setDisplayMediaRequestHandler })
    vi.mocked(screen.getPrimaryDisplay).mockReturnValue({ id: 22 } as Electron.Display)
    vi.mocked(desktopCapturer.getSources).mockResolvedValue([
      { id: 'screen:11:0', display_id: '11', name: 'Secondary' },
      { id: 'screen:22:0', display_id: '22', name: 'Primary' }
    ] as Electron.DesktopCapturerSource[])
    const service = new CyberColleagueService(50)

    await service._doInit()

    expect(setDisplayMediaRequestHandler).toHaveBeenCalledWith(expect.any(Function))
    const handler = setDisplayMediaRequestHandler.mock.calls[0][0]
    const callback = vi.fn()
    handler({}, callback)
    await Promise.resolve()
    await Promise.resolve()

    expect(desktopCapturer.getSources).toHaveBeenCalledWith({
      types: ['screen'],
      thumbnailSize: { width: 0, height: 0 }
    })
    expect(callback).toHaveBeenCalledWith({ video: expect.objectContaining({ display_id: '22' }) })
    await service._doStop()
  })

  it('asks the managed colleague to respond once after pause-delimited intake ends', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn().mockResolvedValue('可以，先给你一个最小可运行 Demo。') }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const started = service.request('voice_capture_start', undefined, 'desktop:primary')
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"started":true}}\n'))
    await started

    const polled = service.request('voice_capture_poll', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":2,"ok":true,"result":{"segments":["这是第一段项目说明。"],"segments_ingested":1}}\n')
    )
    await polled
    expect(managedExecutor.execute).not.toHaveBeenCalled()

    const finalized = service.request('intake_finalize', undefined, 'desktop:primary')
    expect(bridge.stdin.write).toHaveBeenCalledTimes(3)
    const snapshotPayload = JSON.parse(bridge.stdin.write.mock.calls[2][0])
    expect(snapshotPayload).toMatchObject({
      method: 'intake_snapshot',
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":3,"ok":true,"result":{"goal":"课程项目","transcript":"请给我一个简单 Demo。","segments_ingested":1,"missing_questions":[]}}\n'
      )
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(4))
    const finalPayload = JSON.parse(bridge.stdin.write.mock.calls[3][0])
    expect(finalPayload).toMatchObject({
      method: 'intake_finalize',
      params: { reply: '可以，先给你一个最小可运行 Demo。' },
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":4,"ok":true,"result":{"reply":"可以，先给你一个最小可运行 Demo。"}}\n')
    )

    await expect(finalized).resolves.toEqual({ reply: '可以，先给你一个最小可运行 Demo。' })
    expect(managedExecutor.execute).toHaveBeenCalledWith(expect.stringContaining('请给我一个简单 Demo。'), {
      timeoutMs: 20_000,
      effort: 'low',
      thinking: { type: 'disabled' }
    })
    service.stop()
  })

  it('returns the managed reply when the bridge persistence acknowledgement fails', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn().mockResolvedValue('这是已经生成的最终回复。') }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const finalized = service.request('intake_finalize', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":1,"ok":true,"result":{"goal":"课程项目","transcript":"请给出 Demo。","segments_ingested":1,"missing_questions":[]}}\n'
      )
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(2))
    bridge.stdout.emit('data', Buffer.from('{"id":2,"ok":false,"error":"disk busy"}\n'))

    await expect(finalized).resolves.toMatchObject({
      reply: '这是已经生成的最终回复。',
      persisted: false,
      persistence_warning: 'disk busy'
    })
    service.stop()
  })

  it('falls back to the local bridge reply when managed intake understanding is unavailable', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn().mockRejectedValue(new Error('model unavailable')) }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const started = service.request('voice_capture_start', undefined, 'desktop:primary')
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"started":true}}\n'))
    await started

    const stopped = service.request('voice_capture_stop', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":2,"ok":true,"result":{"segments":["这是停止前的最后一句。"],"segments_ingested":1}}\n')
    )
    await stopped
    expect(managedExecutor.execute).not.toHaveBeenCalled()

    const finalized = service.request('intake_finalize', undefined, 'desktop:primary')
    expect(bridge.stdin.write).toHaveBeenCalledTimes(3)
    expect(JSON.parse(bridge.stdin.write.mock.calls[2][0])).toMatchObject({
      method: 'intake_snapshot',
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":3,"ok":true,"result":{"goal":"课程项目","transcript":"这是停止前的最后一句。","segments_ingested":1,"missing_questions":["截止时间是什么时候？"]}}\n'
      )
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(4))
    expect(JSON.parse(bridge.stdin.write.mock.calls[3][0])).toMatchObject({
      method: 'intake_finalize',
      session_key: 'desktop:primary'
    })
    expect(JSON.parse(bridge.stdin.write.mock.calls[3][0])).not.toHaveProperty('params.reply')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":4,"ok":true,"result":{"reply":"我理解了最后一句说明。还需要确认交付时间。"}}\n')
    )

    await expect(finalized).resolves.toEqual({ reply: '我理解了最后一句说明。还需要确认交付时间。' })
    expect(managedExecutor.execute).toHaveBeenCalledOnce()
    service.stop()
  })

  it('honors explicit bridge source and Python runtime overrides', () => {
    process.env.CYBERCOLLEAGUE_DIR = '/custom/cybercolleague'
    process.env.CYBERCOLLEAGUE_PYTHON = '/custom/python'

    expect(resolveBridgeCwd()).toBe('/custom/cybercolleague')
    expect(resolvePythonPath()).toBe('/custom/python')
  })

  it('honors an explicit bundled speech model only when its weights exist', () => {
    const modelDirectory = mkdtempSync(path.join(tmpdir(), 'cybercolleague-whisper-'))
    try {
      process.env.CYBERCOLLEAGUE_WHISPER_MODEL = modelDirectory
      expect(resolveBundledWhisperModel()).toBeUndefined()

      writeFileSync(path.join(modelDirectory, 'model.bin'), 'weights')
      expect(resolveBundledWhisperModel()).toBe(modelDirectory)
    } finally {
      rmSync(modelDirectory, { recursive: true })
    }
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
