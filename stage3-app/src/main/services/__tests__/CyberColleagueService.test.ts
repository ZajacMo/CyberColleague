import { EventEmitter } from 'node:events'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

import { BrowserWindow, desktopCapturer, screen, session, webContents } from 'electron'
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
  compactExecutionReply,
  resolveBridgeCwd,
  resolveBridgeEnvFile,
  resolveBridgeStateDir,
  resolvePythonPath,
  saveSharedMicrophoneAudio
} = await import('../CyberColleagueService')
const originalBridgeDir = process.env.CYBERCOLLEAGUE_DIR
const originalBridgeExecutable = process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE
const originalPythonPath = process.env.CYBERCOLLEAGUE_PYTHON
const originalEnvFile = process.env.CYBERCOLLEAGUE_ENV_FILE
const originalWhisperModel = process.env.CYBERCOLLEAGUE_WHISPER_MODEL
const originalStateDir = process.env.CYBERCOLLEAGUE_STATE_DIR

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

async function flushMicrotasksUntil(predicate: () => boolean): Promise<void> {
  for (let index = 0; index < 20 && !predicate(); index += 1) {
    await Promise.resolve()
  }
  expect(predicate()).toBe(true)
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
    restoreEnv('CYBERCOLLEAGUE_ENV_FILE', originalEnvFile)
    restoreEnv('CYBERCOLLEAGUE_WHISPER_MODEL', originalWhisperModel)
    restoreEnv('CYBERCOLLEAGUE_STATE_DIR', originalStateDir)
  })

  it('reduces a successful execution delivery to one user-facing sentence', () => {
    expect(
      compactExecutionReply(
        '任务任务已完成任务已完成。已在你的桌面生成 Word 文档：\n\n**位置：** `/Users/test/Desktop/result.docx`'
      )
    ).toBe('任务已完成。')
    expect(compactExecutionReply('需要你确认是否允许发布到公网。\n\n内部执行细节')).toBe(
      '需要你确认是否允许发布到公网。'
    )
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

  it('cancels the managed executor even when no intake execution is active', async () => {
    const managedExecutor = { execute: vi.fn(), cancel: vi.fn().mockReturnValue(true) }
    const service = new CyberColleagueService(50, managedExecutor)
    await expect(service.request('intake_execution_cancel')).resolves.toEqual({ status: 'idle' })
    expect(managedExecutor.cancel).toHaveBeenCalledOnce()
    expect(mockSpawn).not.toHaveBeenCalled()
    service.stop()
  })

  it('uses the registered CyberColleague state directory', () => {
    expect(resolveBridgeStateDir()).toBe('/mock/feature.cybercolleague.state')
  })

  it('keeps API configuration outside the packaged application', () => {
    process.env.CYBERCOLLEAGUE_ENV_FILE = '/private/CyberColleague/runtime.env'

    expect(resolveBridgeEnvFile('/mock/runtime')).toBe('/private/CyberColleague/runtime.env')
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
    const desktopTextExtract = vi.fn().mockResolvedValue('屏幕上的置顶项目')
    const service = new CyberColleagueService(50, undefined, desktopCapture, undefined, undefined, desktopTextExtract)

    const response = service.request('desktop_capture_test', undefined, 'desktop:primary')
    await flushMicrotasksUntil(() => bridge.stdin.write.mock.calls.length > 0)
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
        capture_dir: path.join('/mock/feature.cybercolleague.state', 'conversation-captures'),
        width: 1728,
        height: 1117,
        ocr_text: '屏幕上的置顶项目'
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
    const desktopTextExtract = vi.fn().mockResolvedValue('置顶：设计 MoE 解码框架；梳理 SSD 实验框架')
    const service = new CyberColleagueService(50, undefined, undefined, sharedFrameSave, undefined, desktopTextExtract)
    const frame = {
      data_url: 'data:image/jpeg;base64,c2NyZWVu',
      width: 1920,
      height: 1080
    }

    const response = service.request('desktop_frame_ingest', frame, 'desktop:primary')
    await flushMicrotasksUntil(() => bridge.stdin.write.mock.calls.length > 0)
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"captured":true}}\n'))

    await expect(response).resolves.toMatchObject({
      captured: true,
      backend: 'shared_display_stream',
      capture: { path: '/mock/captures/shared-screen.jpg', width: 1920, height: 1080 }
    })
    expect(sharedFrameSave).toHaveBeenCalledWith('/mock/feature.cybercolleague.state', frame)
    expect(desktopTextExtract).toHaveBeenCalledWith('/mock/captures/shared-screen.jpg')
    expect(payload).toMatchObject({
      method: 'ingest_desktop_capture',
      params: {
        path: '/mock/captures/shared-screen.jpg',
        capture_dir: path.join('/mock/feature.cybercolleague.state', 'conversation-captures'),
        width: 1920,
        height: 1080,
        ocr_text: '置顶：设计 MoE 解码框架；梳理 SSD 实验框架'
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

  it('routes composer voice as a current-task supplement', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const microphoneAudioSave = vi.fn().mockResolvedValue({
      path: '/mock/voice/supplement.wav',
      mime_type: 'audio/wav',
      bytes: 64
    })
    const service = new CyberColleagueService(50, undefined, undefined, undefined, microphoneAudioSave)
    const audio = { data_url: 'data:audio/wav;base64,YXVkaW8=', mime_type: 'audio/wav' }

    const response = service.request('conversation_voice_chunk', audio, 'desktop:primary')
    await Promise.resolve()
    await Promise.resolve()
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"transcript":"补充当前任务"}}\n'))

    await expect(response).resolves.toEqual({ transcript: '补充当前任务' })
    expect(payload).toMatchObject({
      method: 'conversation_voice_chunk',
      params: { path: '/mock/voice/supplement.wav', source: 'renderer' },
      session_key: 'desktop:primary'
    })
    service.stop()
  })

  it('routes a spoken clarification through the dedicated intake answer method', async () => {
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const microphoneAudioSave = vi.fn().mockResolvedValue({
      path: '/mock/voice/answer.wav',
      mime_type: 'audio/wav',
      bytes: 64
    })
    const service = new CyberColleagueService(50, undefined, undefined, undefined, microphoneAudioSave)
    const audio = {
      data_url: 'data:audio/wav;base64,UklGRg==',
      mime_type: 'audio/wav'
    }

    const response = service.request('intake_answer_chunk', audio, 'desktop:primary')
    await Promise.resolve()
    await Promise.resolve()
    const payload = JSON.parse(bridge.stdin.write.mock.calls[0][0])
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"transcript":"交付一个本地 Demo","transcribed":true}}\n')
    )

    await expect(response).resolves.toEqual({ transcript: '交付一个本地 Demo', transcribed: true })
    expect(payload).toMatchObject({
      method: 'intake_answer_chunk',
      params: {
        path: '/mock/voice/answer.wav',
        mime_type: 'audio/wav',
        bytes: 64,
        source: 'renderer'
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
    handler({ userGesture: true }, callback)
    await Promise.resolve()
    await Promise.resolve()

    expect(desktopCapturer.getSources).toHaveBeenCalledWith({
      types: ['screen'],
      thumbnailSize: { width: 0, height: 0 }
    })
    expect(callback).toHaveBeenCalledWith({ video: expect.objectContaining({ display_id: '22' }) })
    await service._doStop()
  })

  it('shares the display containing the requesting workbench instead of another monitor', async () => {
    const setDisplayMediaRequestHandler = vi.fn()
    Object.assign(session.defaultSession, { setDisplayMediaRequestHandler })
    const bounds = { x: 1920, y: 0, width: 1000, height: 700 }
    vi.mocked(screen.getPrimaryDisplay).mockReturnValue({ id: 22 } as Electron.Display)
    vi.mocked(screen.getDisplayMatching).mockReturnValue({ id: 11 } as Electron.Display)
    vi.mocked(webContents.fromFrame).mockReturnValue({} as Electron.WebContents)
    vi.mocked(BrowserWindow.fromWebContents).mockReturnValue({ getBounds: () => bounds } as Electron.BrowserWindow)
    vi.mocked(desktopCapturer.getSources).mockResolvedValue([
      { id: 'screen:22:0', display_id: '22', name: 'Primary' },
      { id: 'screen:11:0', display_id: '11', name: 'Workbench display' }
    ] as Electron.DesktopCapturerSource[])
    const service = new CyberColleagueService(50)
    await service._doInit()
    const callback = vi.fn()

    setDisplayMediaRequestHandler.mock.calls[0][0]({ frame: {}, userGesture: true }, callback)
    await flushMicrotasksUntil(() => callback.mock.calls.length > 0)

    expect(screen.getDisplayMatching).toHaveBeenCalledWith(bounds)
    expect(callback).toHaveBeenCalledWith({ video: expect.objectContaining({ display_id: '11' }) })
    await service._doStop()
  })

  it('does not silently share another display if the workbench display is unavailable', async () => {
    const setDisplayMediaRequestHandler = vi.fn()
    Object.assign(session.defaultSession, { setDisplayMediaRequestHandler })
    vi.mocked(screen.getDisplayMatching).mockReturnValue({ id: 11 } as Electron.Display)
    vi.mocked(webContents.fromFrame).mockReturnValue({} as Electron.WebContents)
    vi.mocked(BrowserWindow.fromWebContents).mockReturnValue({
      getBounds: () => ({ x: 1920, y: 0, width: 1000, height: 700 })
    } as Electron.BrowserWindow)
    vi.mocked(desktopCapturer.getSources).mockResolvedValue([
      { id: 'screen:22:0', display_id: '22', name: 'Other display' }
    ] as Electron.DesktopCapturerSource[])
    const service = new CyberColleagueService(50)
    await service._doInit()
    const callback = vi.fn()

    setDisplayMediaRequestHandler.mock.calls[0][0]({ frame: {}, userGesture: true }, callback)
    await flushMicrotasksUntil(() => callback.mock.calls.length > 0)

    expect(callback).toHaveBeenCalledExactlyOnceWith(null)
    await service._doStop()
  })

  it('denies display capture without a user gesture before enumerating displays', async () => {
    const setDisplayMediaRequestHandler = vi.fn()
    Object.assign(session.defaultSession, { setDisplayMediaRequestHandler })
    const service = new CyberColleagueService(50)
    await service._doInit()
    const callback = vi.fn()

    setDisplayMediaRequestHandler.mock.calls[0][0]({ userGesture: false }, callback)

    expect(callback).toHaveBeenCalledExactlyOnceWith(null)
    expect(desktopCapturer.getSources).not.toHaveBeenCalled()
    await service._doStop()
  })

  it('lets the tool-free intake runtime respond once after pause-delimited intake ends', async () => {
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
    const finalPayload = JSON.parse(bridge.stdin.write.mock.calls[2][0])
    expect(finalPayload).toMatchObject({
      method: 'intake_finalize',
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":3,"ok":true,"result":{"reply":"可以，先给你一个最小可运行 Demo。"}}\n')
    )

    await expect(finalized).resolves.toEqual({ reply: '可以，先给你一个最小可运行 Demo。' })
    expect(managedExecutor.execute).not.toHaveBeenCalled()
    service.stop()
  })

  it('passes an explicit intake reply straight to the bridge', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn().mockResolvedValue('这是已经生成的最终回复。') }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const finalized = service.request('intake_finalize', { reply: '这是已经生成的最终回复。' }, 'desktop:primary')
    expect(JSON.parse(bridge.stdin.write.mock.calls[0][0])).toMatchObject({
      method: 'intake_finalize',
      params: { reply: '这是已经生成的最终回复。' },
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"reply":"这是已经生成的最终回复。"}}\n'))

    await expect(finalized).resolves.toEqual({ reply: '这是已经生成的最终回复。' })
    expect(managedExecutor.execute).not.toHaveBeenCalled()
    service.stop()
  })

  it('does not reuse the managed execution agent for intake synthesis', async () => {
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
      method: 'intake_finalize',
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit('data', Buffer.from('{"id":3,"ok":true,"result":{"reply":"我理解了最后一句说明。"}}\n'))

    await expect(finalized).resolves.toEqual({ reply: '我理解了最后一句说明。' })
    expect(managedExecutor.execute).not.toHaveBeenCalled()
    service.stop()
  })

  it('starts a ready intake in the background and exposes its real status until completion', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn().mockResolvedValue('已经开始搭建课程项目。'),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const execution = service.request('intake_execute', undefined, 'desktop:primary')
    expect(JSON.parse(bridge.stdin.write.mock.calls[0][0])).toMatchObject({
      method: 'brain_handoff',
      session_key: 'desktop:primary'
    })
    await expect(execution).resolves.toMatchObject({ status: 'starting', execution_id: expect.any(String) })
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"goal":"完成数据结构课程设计","agent_context":"目标与屏幕材料摘要"}}\n')
    )

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(2))
    expect(managedExecutor.execute).toHaveBeenCalledWith(
      expect.stringContaining('当前任务目标：完成数据结构课程设计'),
      { newSession: true, timeoutMs: 1_800_000 }
    )
    expect(managedExecutor.execute.mock.calls[0][0]).toContain('目标与屏幕材料摘要')
    await expect(service.request('intake_execution_status')).resolves.toMatchObject({ status: 'running' })
    expect(JSON.parse(bridge.stdin.write.mock.calls[1][0])).toMatchObject({
      method: 'collaboration_tick',
      params: { user_message: '' },
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit('data', Buffer.from('{"id":2,"ok":true,"result":{"action":"complete"}}\n'))

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(3))
    expect(JSON.parse(bridge.stdin.write.mock.calls[2][0])).toMatchObject({
      method: 'execution_reply_record',
      params: { reply: '已经开始搭建课程项目。' },
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit('data', Buffer.from('{"id":3,"ok":true,"result":{"reply":"已经开始搭建课程项目。"}}\n'))

    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({
        status: 'completed',
        reply: '已经开始搭建课程项目。'
      })
    })
    service.stop()
  })

  it('pauses on a stage-two blocker and resumes the same execution after a spoken answer', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn().mockResolvedValueOnce('请确认预算。').mockResolvedValueOnce('任务已完成。'),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    await service.request('intake_execute', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"goal":"跑预实验并输出结果","agent_context":"已精读实验要求"}}\n')
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(2))
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":2,"ok":true,"result":{"action":"wait_for_user","question":"继续实验需要付费算力，请确认预算上限。","question_id":"cost-1"}}\n'
      )
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(3))
    bridge.stdout.emit('data', Buffer.from('{"id":3,"ok":true,"result":{"reply":"saved"}}\n'))

    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({
        status: 'waiting_for_user',
        question: '继续实验需要付费算力，请确认预算上限。',
        question_id: 'cost-1'
      })
    })

    const resumed = service.request(
      'intake_execution_answer',
      { answer: '可以使用 AutoDL，预算上限 20 元，超过就停止。' },
      'desktop:primary'
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(4))
    expect(JSON.parse(bridge.stdin.write.mock.calls[3][0])).toMatchObject({
      method: 'collaboration_tick',
      params: {
        user_message:
          '用户针对第二轮阻塞问题“继续实验需要付费算力，请确认预算上限。”回答：可以使用 AutoDL，预算上限 20 元，超过就停止。'
      }
    })
    bridge.stdout.emit('data', Buffer.from('{"id":4,"ok":true,"result":{"action":"plan_task"}}\n'))
    await expect(resumed).resolves.toMatchObject({ status: 'running' })

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(5))
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":5,"ok":true,"result":{"goal":"跑预实验并输出结果","agent_context":"预算已确认"}}\n')
    )
    await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledTimes(2))
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('继续实验需要付费算力，请确认预算上限。')
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('预算上限 20 元')
    expect(managedExecutor.execute.mock.calls[1][1]).toMatchObject({ newSession: false })
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(6))
    bridge.stdout.emit('data', Buffer.from('{"id":6,"ok":true,"result":{"action":"complete"}}\n'))
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(7))
    bridge.stdout.emit('data', Buffer.from('{"id":7,"ok":true,"result":{"reply":"任务已完成。"}}\n'))

    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({
        status: 'completed',
        reply: '任务已完成。'
      })
    })
    service.stop()
  })

  it('keeps the pending blocker context when speech recognition returns a plausible homophone', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn().mockResolvedValueOnce('请确认预算。').mockResolvedValueOnce('任务已完成。'),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    await service.request('intake_execute', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"goal":"跑预实验","agent_context":"需要 AutoDL"}}\n')
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(2))
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":2,"ok":true,"result":{"action":"wait_for_user","question":"付费前请确认预算上限。","question_id":"cost-2"}}\n'
      )
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(3))
    bridge.stdout.emit('data', Buffer.from('{"id":3,"ok":true,"result":{"reply":"saved"}}\n'))
    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({ status: 'waiting_for_user' })
    })

    const resumed = service.request(
      'intake_execution_answer',
      { answer: '计算上限是20元，只能使用本地小样本。' },
      'desktop:primary'
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(4))
    expect(JSON.parse(bridge.stdin.write.mock.calls[3][0])).toMatchObject({
      method: 'collaboration_tick',
      params: {
        user_message: '用户针对第二轮阻塞问题“付费前请确认预算上限。”回答：计算上限是20元，只能使用本地小样本。'
      }
    })
    bridge.stdout.emit('data', Buffer.from('{"id":4,"ok":true,"result":{"action":"plan_task"}}\n'))
    await expect(resumed).resolves.toMatchObject({ status: 'running' })

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(5))
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":5,"ok":true,"result":{"goal":"跑预实验","agent_context":"预算问题已回答"}}\n')
    )
    await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledTimes(2))
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('付费前请确认预算上限。')
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('计算上限是20元')

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(6))
    bridge.stdout.emit('data', Buffer.from('{"id":6,"ok":true,"result":{"action":"complete"}}\n'))
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(7))
    bridge.stdout.emit('data', Buffer.from('{"id":7,"ok":true,"result":{"reply":"任务已完成。"}}\n'))
    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({ status: 'completed' })
    })
    service.stop()
  })

  it('keeps working in the same session until the shared brain explicitly reports completion', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn().mockResolvedValueOnce('已经完成研究。').mockResolvedValueOnce('任务已完成。'),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    await service.request('intake_execute', undefined, 'desktop:primary')
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"goal":"完成课程项目","agent_context":"已有屏幕材料"}}\n')
    )
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(2))
    bridge.stdout.emit(
      'data',
      Buffer.from(
        '{"id":2,"ok":true,"result":{"action":"plan_task","reason":"研究完成但还没有执行计划","next_tool":"plan_update"}}\n'
      )
    )

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(3))
    expect(JSON.parse(bridge.stdin.write.mock.calls[2][0])).toMatchObject({
      method: 'brain_handoff',
      session_key: 'desktop:primary'
    })
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":3,"ok":true,"result":{"goal":"完成课程项目","agent_context":"研究已完成"}}\n')
    )
    await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledTimes(2))
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('上一轮尚未完成')
    expect(managedExecutor.execute.mock.calls[1][0]).toContain('plan_task')
    expect(managedExecutor.execute.mock.calls[1][1]).toMatchObject({ newSession: false })

    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(4))
    bridge.stdout.emit('data', Buffer.from('{"id":4,"ok":true,"result":{"action":"complete"}}\n'))
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(5))
    expect(JSON.parse(bridge.stdin.write.mock.calls[4][0])).toMatchObject({
      method: 'execution_reply_record',
      params: { reply: '任务已完成。' }
    })
    bridge.stdout.emit('data', Buffer.from('{"id":5,"ok":true,"result":{"reply":"任务已完成。"}}\n'))

    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({
        status: 'completed',
        reply: '任务已完成。',
        cycle: 2,
        current_action: 'complete'
      })
    })
    service.stop()
  })

  it('stops a long task after three identical directives instead of running empty cycles indefinitely', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn().mockResolvedValue('我会继续处理。'),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)
    const handoff = '{"goal":"整理长期研究报告","agent_context":"尚未记录新的工具结果"}'
    const unchangedDirective = '{"action":"execute_plan","target":"收集论文证据","reason":"仍缺少论文证据"}'

    await service.request('intake_execute', undefined, 'desktop:primary')
    for (let cycle = 0; cycle < 3; cycle += 1) {
      await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(cycle * 2 + 1))
      bridge.stdout.emit('data', Buffer.from(`{"id":${cycle * 2 + 1},"ok":true,"result":${handoff}}\n`))
      await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledTimes(cycle + 1))
      await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledTimes(cycle * 2 + 2))
      bridge.stdout.emit('data', Buffer.from(`{"id":${cycle * 2 + 2},"ok":true,"result":${unchangedDirective}}\n`))
    }

    await vi.waitFor(async () => {
      await expect(service.request('intake_execution_status')).resolves.toMatchObject({
        status: 'failed',
        cycle: 3,
        current_action: 'execute_plan',
        stalled_cycles: 3,
        error: expect.stringContaining('连续 3 轮没有产生新的步骤或验证证据')
      })
    })
    expect(managedExecutor.execute).toHaveBeenCalledTimes(3)
    service.stop()
  })

  it('restores a persisted stage-two question without inventing a bridge turn', async () => {
    vi.useRealTimers()
    const stateDir = mkdtempSync(path.join(tmpdir(), 'cybercolleague-execution-'))
    process.env.CYBERCOLLEAGUE_STATE_DIR = stateDir
    writeFileSync(
      path.join(stateDir, 'intake-execution.json'),
      JSON.stringify({
        execution_id: 'execution-waiting',
        status: 'waiting_for_user',
        started_at: '2026-08-11T10:00:00.000Z',
        updated_at: '2026-08-11T10:01:00.000Z',
        question: '继续使用 AutoDL 需要付费，请确认预算上限。',
        question_id: 'cost-1',
        session_key: 'desktop:primary'
      })
    )
    const service = new CyberColleagueService(5_000, { execute: vi.fn() })

    await expect(service.request('intake_execution_status', undefined, 'desktop:primary')).resolves.toMatchObject({
      status: 'waiting_for_user',
      question: '继续使用 AutoDL 需要付费，请确认预算上限。',
      question_id: 'cost-1'
    })
    expect(mockSpawn).not.toHaveBeenCalled()

    service.stop()
    rmSync(stateDir, { recursive: true, force: true })
  })

  it('resumes a persisted running task in the same managed session and warns against repeated effects', async () => {
    vi.useRealTimers()
    const stateDir = mkdtempSync(path.join(tmpdir(), 'cybercolleague-recovery-'))
    process.env.CYBERCOLLEAGUE_STATE_DIR = stateDir
    writeFileSync(
      path.join(stateDir, 'intake-execution.json'),
      JSON.stringify({
        execution_id: 'execution-running',
        status: 'running',
        started_at: '2026-08-11T10:00:00.000Z',
        updated_at: '2026-08-11T10:02:00.000Z',
        session_key: 'desktop:primary'
      })
    )
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn<(message: string, options?: { newSession?: boolean }) => Promise<string>>(
        () => new Promise<string>(() => undefined)
      ),
      beginTask: vi.fn()
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    await expect(service.request('intake_execution_status', undefined, 'desktop:primary')).resolves.toMatchObject({
      status: 'running',
      execution_id: 'execution-running'
    })
    await vi.waitFor(() => expect(bridge.stdin.write).toHaveBeenCalledOnce())
    bridge.stdout.emit(
      'data',
      Buffer.from('{"id":1,"ok":true,"result":{"goal":"完成课程项目","agent_context":"已有文件"}}\n')
    )
    await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledOnce())
    expect(managedExecutor.beginTask).toHaveBeenCalledWith('execution-running')
    expect(managedExecutor.execute.mock.calls[0][0]).toContain('先核验已经生成的文件、外部任务和付费操作')
    expect(managedExecutor.execute.mock.calls[0][1]).toMatchObject({ newSession: false })

    service.stop()
    rmSync(stateDir, { recursive: true, force: true })
  })

  it('cancels an active intake execution instead of leaving a false running state', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = {
      execute: vi.fn(() => new Promise<string>(() => undefined)),
      beginTask: vi.fn(),
      cancel: vi.fn().mockReturnValue(true)
    }
    const service = new CyberColleagueService(5_000, managedExecutor)

    await service.request('intake_execute', undefined, 'desktop:primary')
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"goal":"完成课程项目"}}\n'))
    await vi.waitFor(() => expect(managedExecutor.execute).toHaveBeenCalledOnce())

    await expect(service.request('intake_execution_cancel')).resolves.toMatchObject({ status: 'cancelled' })
    expect(managedExecutor.cancel).toHaveBeenCalledOnce()
    await expect(service.request('intake_execution_status')).resolves.toMatchObject({ status: 'cancelled' })
    service.stop()
  })

  it('marks the next managed turn as a fresh task when the shared brain resets', async () => {
    vi.useRealTimers()
    const bridge = fakeBridgeProcess()
    mockSpawn.mockReturnValue(bridge)
    const managedExecutor = { execute: vi.fn(), beginTask: vi.fn() }
    const service = new CyberColleagueService(5_000, managedExecutor)

    const reset = service.request('brain_reset', undefined, 'desktop:primary')
    expect(managedExecutor.beginTask).toHaveBeenCalledOnce()
    bridge.stdout.emit('data', Buffer.from('{"id":1,"ok":true,"result":{"goal":""}}\n'))

    await expect(reset).resolves.toEqual({ goal: '' })
    service.stop()
  })

  it('honors explicit bridge source and Python runtime overrides', () => {
    process.env.CYBERCOLLEAGUE_DIR = '/custom/cybercolleague'
    process.env.CYBERCOLLEAGUE_PYTHON = '/custom/python'

    expect(resolveBridgeCwd()).toBe('/custom/cybercolleague')
    expect(resolvePythonPath()).toBe('/custom/python')
  })

  // bundled Whisper model removed — STT is now cloud-only (Groq)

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
