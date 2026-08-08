import { type ChildProcessWithoutNullStreams, spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { mkdir, unlink, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { application } from '@application'
import { loggerService } from '@logger'
import { BaseService, Injectable, Phase, ServicePhase } from '@main/core/lifecycle'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { IpcChannel } from '@shared/IpcChannel'
import { desktopCapturer, screen, session } from 'electron'

import {
  capturePrimaryDesktop,
  type DesktopCaptureResult,
  saveSharedDesktopFrame,
  type SharedDesktopFrame
} from '../mcpServers/cybercolleagueScreenCapture'
import { CyberColleagueManagedExecutor } from './cybercolleague/ManagedExecutor'

const logger = loggerService.withContext('CyberColleagueService')

type PendingRequest = {
  resolve: (value: unknown) => void
  reject: (error: Error) => void
  onChunk?: (chunk: string) => void
  timer: NodeJS.Timeout
}

type BridgeMessage = {
  id?: number
  ok?: boolean
  result?: unknown
  error?: unknown
  chunk?: string
}

export function resolveBridgeCwd(): string {
  if (process.env.CYBERCOLLEAGUE_DIR) return process.env.CYBERCOLLEAGUE_DIR
  if (process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE) {
    return path.dirname(process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE)
  }

  const candidates = [
    application.getPath('feature.cybercolleague.runtime'),
    process.cwd(),
    path.resolve(process.cwd(), '..')
  ].filter((candidate): candidate is string => Boolean(candidate))
  return candidates.find(hasBridgeRuntime) || candidates[0]
}

export function resolveBridgeExecutable(cwd: string = resolveBridgeCwd()): string | undefined {
  const configured = process.env.CYBERCOLLEAGUE_BRIDGE_EXECUTABLE
  if (configured) {
    return existsSync(configured) ? configured : undefined
  }

  const candidate = path.join(cwd, process.platform === 'win32' ? 'cybercolleague-bridge.exe' : 'cybercolleague-bridge')
  return existsSync(candidate) ? candidate : undefined
}

export function resolvePythonPath(cwd: string = resolveBridgeCwd()): string {
  if (process.env.CYBERCOLLEAGUE_PYTHON) return process.env.CYBERCOLLEAGUE_PYTHON

  const executable = process.platform === 'win32' ? 'python.exe' : 'python3'
  const candidates = [
    path.join(cwd, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'),
    process.resourcesPath && path.join(process.resourcesPath, 'python', 'bin', executable)
  ].filter((candidate): candidate is string => Boolean(candidate))
  return candidates.find((candidate) => existsSync(candidate)) || (process.platform === 'win32' ? 'python' : 'python3')
}

export function resolveBridgeStateDir(): string {
  return process.env.CYBERCOLLEAGUE_STATE_DIR || application.getPath('feature.cybercolleague.state')
}

export function resolveBundledWhisperModel(cwd: string = resolveBridgeCwd()): string | undefined {
  const configured = process.env.CYBERCOLLEAGUE_WHISPER_MODEL
  if (configured && existsSync(path.join(configured, 'model.bin'))) return configured

  const candidate = path.join(cwd, 'faster-whisper-large-v3-turbo')
  return existsSync(path.join(candidate, 'model.bin')) ? candidate : undefined
}

const DEFAULT_REQUEST_TIMEOUT_MS = 60_000
const LONG_REQUEST_TIMEOUT_MS = 300_000
const LIVE_VOICE_REQUEST_TIMEOUT_MS = 120_000

type ManagedExecutor = {
  execute(
    message: string,
    options?: { timeoutMs?: number; effort?: 'low'; thinking?: { type: 'disabled' } }
  ): Promise<string>
}

type IntakeSnapshot = {
  goal?: string
  transcript?: string
  segments_ingested?: number
  missing_questions?: unknown
}

type SharedMicrophoneAudio = {
  capture_id?: string
  data_url: string
  mime_type?: string
}

type SavedMicrophoneAudio = {
  bytes: number
  mime_type: string
  path: string
}

@Injectable('CyberColleagueService')
@ServicePhase(Phase.WhenReady)
export class CyberColleagueService extends BaseService {
  private process: ChildProcessWithoutNullStreams | null = null
  private nextId = 1
  private stdoutBuffer = ''
  private pending = new Map<number, PendingRequest>()
  private activeExecution: Promise<unknown> | null = null

  constructor(
    private readonly requestTimeoutMs: number = resolveRequestTimeoutMs(),
    private readonly managedExecutor: ManagedExecutor = new CyberColleagueManagedExecutor(),
    private readonly desktopCapture: (workspace: string) => Promise<DesktopCaptureResult> = capturePrimaryDesktop,
    private readonly sharedFrameSave: (
      workspace: string,
      frame: SharedDesktopFrame
    ) => Promise<DesktopCaptureResult> = saveSharedDesktopFrame,
    private readonly microphoneAudioSave: (
      workspace: string,
      audio: SharedMicrophoneAudio
    ) => Promise<SavedMicrophoneAudio> = saveSharedMicrophoneAudio
  ) {
    super()
  }

  protected onInit(): void {
    session.defaultSession.setDisplayMediaRequestHandler?.((_request, callback) => {
      void desktopCapturer
        .getSources({ types: ['screen'], thumbnailSize: { width: 0, height: 0 } })
        .then((sources) => {
          const primaryDisplayId = String(screen.getPrimaryDisplay().id)
          const source = sources.find((item) => item.display_id === primaryDisplayId) || sources[0]
          callback(source ? { video: source } : {})
        })
        .catch((error) => {
          const cause = toError(error)
          logger.error(`Failed to start desktop sharing: ${cause.message}`, cause)
          callback({})
        })
    })
    this.ipcHandle(IpcChannel.CyberColleague_Execute, (_event, message: string) => this.execute(message))
    this.ipcHandle(IpcChannel.CyberColleague_Request, (_event, method: string, params: unknown, sessionKey?: string) =>
      this.request(method, params, sessionKey)
    )
    this.ipcHandle(IpcChannel.CyberColleague_StreamChat, (event, text: string, sessionKey?: string) =>
      this.requestStream(
        'stream_chat',
        { text },
        (chunk) => event.sender.send('cybercolleague:chunk', chunk),
        sessionKey
      )
    )
  }

  protected onStop(): void {
    this.stop()
  }

  protected onDestroy(): void {
    this.stop()
  }

  execute(message: string): Promise<unknown> {
    const nextMessage = message.trim()
    if (!nextMessage) {
      return Promise.reject(new Error('执行指令不能为空。'))
    }
    if (this.activeExecution) return this.activeExecution

    this.activeExecution = this.runManagedExecution(nextMessage).finally(() => {
      this.activeExecution = null
    })
    return this.activeExecution
  }

  private async runManagedExecution(message: string): Promise<unknown> {
    const reply = await this.managedExecutor.execute(message)
    const handoff = await this.request('brain_handoff', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
    return { reply, handoff }
  }

  start(): void {
    if (this.process) {
      return
    }

    const cwd = resolveBridgeCwd()
    const bridgeExecutable = resolveBridgeExecutable(cwd)

    if (!bridgeExecutable && !hasBridgeSource(cwd)) {
      throw new Error(`CyberColleague bridge runtime was not found under: ${cwd}`)
    }

    try {
      const command = bridgeExecutable || resolvePythonPath(cwd)
      const args = bridgeExecutable ? [] : ['-m', 'cybercolleague.bridge']
      const bundledWhisperModel = resolveBundledWhisperModel(cwd)
      const bridgeProcess = spawn(command, args, {
        cwd,
        windowsHide: true,
        env: {
          ...process.env,
          PYTHONUNBUFFERED: '1',
          ...(bundledWhisperModel ? { CYBERCOLLEAGUE_WHISPER_MODEL: bundledWhisperModel } : {})
        }
      })
      this.process = bridgeProcess
    } catch (error) {
      logger.error('Failed to spawn CyberColleague bridge', error as Error)
      throw toError(error)
    }

    const bridgeProcess = this.process
    bridgeProcess.stdout.on('data', (data: Buffer) => {
      this.handleStdout(data.toString('utf8'))
    })

    bridgeProcess.stderr.on('data', (data: Buffer) => {
      logger.warn(data.toString('utf8').trim())
    })

    bridgeProcess.on('error', (error) => {
      logger.error('CyberColleague bridge process error', error)
      if (this.process !== bridgeProcess) return
      this.process = null
      this.rejectAll(error)
    })

    bridgeProcess.on('exit', (code, signal) => {
      logger.warn(`CyberColleague bridge exited with code ${code ?? 'null'} and signal ${signal ?? 'null'}`)
      if (this.process !== bridgeProcess) return
      this.process = null
      this.stdoutBuffer = ''
      this.rejectAll(
        new Error(`CyberColleague bridge exited with code ${code ?? 'null'} and signal ${signal ?? 'null'}`)
      )
    })
  }

  request(method: string, params?: unknown, sessionKey?: string): Promise<unknown> {
    if (method === 'desktop_capture_test') return this.testDesktopCapture(sessionKey)
    if (method === 'desktop_frame_ingest') return this.ingestSharedDesktopFrame(params, sessionKey)
    if (method === 'voice_capture_chunk') return this.ingestMicrophoneAudio(params, sessionKey)
    if (method === 'intake_finalize') return this.finalizeIntake(params, sessionKey)
    return this.send(method, params, undefined, sessionKey)
  }

  private async finalizeIntake(params: unknown, sessionKey?: string): Promise<unknown> {
    const explicitReply = isRecord(params) && typeof params.reply === 'string' ? params.reply.trim() : ''
    if (explicitReply) return this.send('intake_finalize', { reply: explicitReply }, undefined, sessionKey)

    const snapshot = (await this.send('intake_snapshot', undefined, undefined, sessionKey)) as IntakeSnapshot
    const transcript = typeof snapshot.transcript === 'string' ? snapshot.transcript.trim() : ''
    const segmentCount = Math.max(0, Number(snapshot.segments_ingested || 0))
    if (!transcript || segmentCount === 0) {
      return this.send('intake_finalize', undefined, undefined, sessionKey)
    }

    let reply = ''
    try {
      reply = (
        await this.managedExecutor.execute(buildIntakeReplyPrompt(snapshot), {
          timeoutMs: 20_000,
          effort: 'low',
          thinking: { type: 'disabled' }
        })
      ).trim()
    } catch (error) {
      logger.warn(`Managed intake understanding failed: ${toError(error).message}`)
    }

    if (!reply) return this.send('intake_finalize', undefined, undefined, sessionKey)

    try {
      return await this.send('intake_finalize', { reply }, undefined, sessionKey)
    } catch (error) {
      // The managed model reply is already complete and its own session is
      // persisted. Never hide that useful result just because the local
      // bridge did not acknowledge the second persistence hop in time.
      logger.error(`Managed intake reply persistence failed: ${toError(error).message}`)
      return {
        reply,
        persisted: false,
        persistence_warning: toError(error).message
      }
    }
  }

  private async testDesktopCapture(sessionKey?: string): Promise<unknown> {
    const capture = await this.desktopCapture(resolveBridgeStateDir())
    const observation = await this.send(
      'ingest_desktop_capture',
      {
        path: capture.path,
        capture_dir: path.join(resolveBridgeStateDir(), 'conversation-captures'),
        width: capture.width,
        height: capture.height
      },
      undefined,
      sessionKey
    )
    return {
      captured: true,
      capture,
      observation,
      backend: 'electron_desktopCapturer'
    }
  }

  private async ingestSharedDesktopFrame(params: unknown, sessionKey?: string): Promise<unknown> {
    if (!isSharedDesktopFrame(params)) throw new Error('Shared desktop frame payload is invalid')
    const capture = await this.sharedFrameSave(resolveBridgeStateDir(), params)
    const observation = await this.send(
      'ingest_desktop_capture',
      {
        path: capture.path,
        capture_dir: path.join(resolveBridgeStateDir(), 'conversation-captures'),
        width: capture.width,
        height: capture.height
      },
      undefined,
      sessionKey
    )
    return {
      captured: true,
      capture,
      observation,
      backend: 'shared_display_stream'
    }
  }

  private async ingestMicrophoneAudio(params: unknown, sessionKey?: string): Promise<unknown> {
    if (!isSharedMicrophoneAudio(params)) throw new Error('Shared microphone audio payload is invalid')
    const audio = await this.microphoneAudioSave(resolveBridgeStateDir(), params)
    const captureId = params.capture_id?.trim()
    try {
      return await this.send(
        'voice_capture_chunk',
        {
          path: audio.path,
          mime_type: audio.mime_type,
          bytes: audio.bytes,
          source: 'renderer',
          ...(captureId ? { capture_id: captureId } : {})
        },
        undefined,
        sessionKey
      )
    } catch (error) {
      await unlink(audio.path).catch(() => undefined)
      throw error
    }
  }

  requestStream(
    method: string,
    params: unknown,
    onChunk: (chunk: string) => void,
    sessionKey?: string
  ): Promise<unknown> {
    if (method === 'stream_chat') return this.streamManagedChat(params, onChunk, sessionKey)
    return this.send(method, params, onChunk, sessionKey)
  }

  private async streamManagedChat(
    params: unknown,
    onChunk: (chunk: string) => void,
    sessionKey?: string
  ): Promise<unknown> {
    const text = isRecord(params) && typeof params.text === 'string' ? params.text.trim() : ''
    if (!text) throw new Error('对话内容不能为空。')

    const reply = (await this.managedExecutor.execute(text)).trim()
    if (!reply) throw new Error('模型没有返回内容，请检查模型服务后重试。')
    onChunk(reply)
    await this.send('managed_chat_record', { text, reply }, undefined, sessionKey)
    return { reply }
  }

  stop(): void {
    const bridgeProcess = this.process
    this.process = null
    this.stdoutBuffer = ''
    this.rejectAll(new Error('CyberColleague bridge stopped'))
    bridgeProcess?.kill()
  }

  private send(
    method: string,
    params?: unknown,
    onChunk?: (chunk: string) => void,
    sessionKey?: string
  ): Promise<unknown> {
    try {
      this.start()
    } catch (error) {
      return Promise.reject(toError(error))
    }

    const bridgeProcess = this.process
    if (!bridgeProcess || !bridgeProcess.stdin.writable) {
      return Promise.reject(new Error('CyberColleague bridge is not available'))
    }

    const id = this.nextId++
    const sessionContext = sessionKey ? { session_key: sessionKey, state_dir: resolveBridgeStateDir() } : {}
    const payload = JSON.stringify({ id, method, params, ...sessionContext }) + '\n'
    const timeoutMs = this.timeoutFor(method)

    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        const pending = this.takePending(id)
        if (!pending) return
        const error = new Error(`CyberColleague request '${method}' timed out after ${timeoutMs}ms`)
        pending.reject(error)
        this.restartAfterTimeout(error, bridgeProcess)
      }, timeoutMs)
      timer.unref?.()
      this.pending.set(id, { resolve, reject, onChunk, timer })

      bridgeProcess.stdin.write(payload, (error) => {
        if (!error) {
          return
        }

        this.takePending(id)
        logger.error('Failed to write CyberColleague request', error)
        reject(error)
      })
    })
  }

  private handleStdout(data: string): void {
    this.stdoutBuffer += data

    let newlineIndex = this.stdoutBuffer.indexOf('\n')
    while (newlineIndex >= 0) {
      const line = this.stdoutBuffer.slice(0, newlineIndex).trim()
      this.stdoutBuffer = this.stdoutBuffer.slice(newlineIndex + 1)

      if (line) {
        this.handleLine(line)
      }

      newlineIndex = this.stdoutBuffer.indexOf('\n')
    }
  }

  private handleLine(line: string): void {
    let message: BridgeMessage

    try {
      message = JSON.parse(line)
    } catch (error) {
      logger.warn(`Failed to parse CyberColleague bridge output: ${line}`, error as Error)
      return
    }

    if (typeof message.id !== 'number') {
      logger.warn(`CyberColleague bridge output missing numeric id: ${line}`)
      return
    }

    const pending = this.pending.get(message.id)
    if (!pending) {
      logger.warn(`CyberColleague bridge response for unknown id: ${message.id}`)
      return
    }

    if (message.chunk !== undefined) {
      pending.timer.refresh?.()
      try {
        pending.onChunk?.(message.chunk)
      } catch (error) {
        logger.warn('CyberColleague stream chunk handler failed', error as Error)
      }
      return
    }

    if (message.ok === true) {
      this.takePending(message.id)?.resolve(message.result)
      return
    }

    if (message.ok === false) {
      this.takePending(message.id)?.reject(toError(message.error))
      return
    }

    this.takePending(message.id)?.reject(new Error(`Invalid CyberColleague bridge response for id: ${message.id}`))
  }

  private rejectAll(error: Error): void {
    for (const pending of this.pending.values()) {
      clearTimeout(pending.timer)
      pending.reject(error)
    }
    this.pending.clear()
  }

  private takePending(id: number): PendingRequest | undefined {
    const pending = this.pending.get(id)
    if (!pending) return undefined
    this.pending.delete(id)
    clearTimeout(pending.timer)
    return pending
  }

  private timeoutFor(method: string): number {
    // Loading a local Whisper model can take longer than the generic bridge
    // timeout on its first chunk. Do not restart the bridge halfway through
    // that warm-up, otherwise every following chunk loses the intake session.
    if (method.startsWith('voice_capture_')) return Math.max(this.requestTimeoutMs, LIVE_VOICE_REQUEST_TIMEOUT_MS)
    return method === 'study_materials'
      ? Math.max(this.requestTimeoutMs, LONG_REQUEST_TIMEOUT_MS)
      : this.requestTimeoutMs
  }

  private restartAfterTimeout(error: Error, bridgeProcess: ChildProcessWithoutNullStreams): void {
    if (this.process !== bridgeProcess) return
    this.process = null
    this.stdoutBuffer = ''
    this.rejectAll(new Error(`CyberColleague bridge restarted after timeout: ${error.message}`))
    bridgeProcess.kill()
  }
}

function hasBridgeSource(cwd: string): boolean {
  return existsSync(path.join(cwd, 'cybercolleague', 'bridge.py'))
}

function hasBridgeRuntime(cwd: string): boolean {
  return Boolean(resolveBridgeExecutable(cwd)) || hasBridgeSource(cwd)
}

function resolveRequestTimeoutMs(): number {
  const configured = Number(process.env.CYBERCOLLEAGUE_REQUEST_TIMEOUT_MS)
  return Number.isFinite(configured) && configured > 0 ? configured : DEFAULT_REQUEST_TIMEOUT_MS
}

function isSharedDesktopFrame(value: unknown): value is SharedDesktopFrame {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false
  const frame = value as Record<string, unknown>
  return typeof frame.data_url === 'string' && typeof frame.width === 'number' && typeof frame.height === 'number'
}

function isSharedMicrophoneAudio(value: unknown): value is SharedMicrophoneAudio {
  if (!isRecord(value)) return false
  if (typeof value.capture_id !== 'undefined' && typeof value.capture_id !== 'string') return false
  return typeof value.data_url === 'string' && value.data_url.startsWith('data:audio/')
}

export async function saveSharedMicrophoneAudio(
  workspace: string,
  audio: SharedMicrophoneAudio
): Promise<SavedMicrophoneAudio> {
  const match = /^data:(audio\/[a-z0-9.+-]+)(?:;[^,]*)?;base64,([a-z0-9+/=]+)$/i.exec(audio.data_url)
  if (!match) throw new Error('Shared microphone audio is not a base64 audio data URL')
  const bytes = Buffer.from(match[2], 'base64')
  if (bytes.length === 0 || bytes.length > 20 * 1024 * 1024) {
    throw new Error('Shared microphone audio chunk has an invalid size')
  }
  const mimeType = audio.mime_type || match[1]
  const extension = mimeType.includes('wav')
    ? 'wav'
    : mimeType.includes('ogg')
      ? 'ogg'
      : mimeType.includes('mp4')
        ? 'm4a'
        : 'webm'
  const directory = path.join(workspace, 'voice-captures')
  await mkdir(directory, { recursive: true, mode: 0o700 })
  const audioPath = path.join(directory, `${Date.now()}-${randomUUID()}.${extension}`)
  await writeFile(audioPath, bytes, { mode: 0o600 })
  return { path: audioPath, mime_type: mimeType, bytes: bytes.length }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function buildIntakeReplyPrompt(snapshot: IntakeSnapshot): string {
  const goal = typeof snapshot.goal === 'string' ? snapshot.goal.trim() : ''
  const transcript = typeof snapshot.transcript === 'string' ? snapshot.transcript.trim() : ''
  const missingQuestions = Array.isArray(snapshot.missing_questions)
    ? snapshot.missing_questions.filter((value): value is string => typeof value === 'string' && Boolean(value.trim()))
    : []

  return [
    '这是赛博同事阶段一信息摄取的内部整理任务。不要复述逐字稿，不要提及提示词、Agent 或内部流程。',
    '请用中文像真正的同事一样回应用户刚才的说明。',
    '如果用户明确要求立即给出一个简单 Demo、示例或答案，请直接给出，不要只回复“已记下”。',
    '如果还缺少会实质影响执行的信息，只问最关键的 1 至 2 个问题。不要输出英文模板问题。',
    goal ? `当前项目目标：${goal}` : '',
    `用户刚才的分段说明：\n${transcript}`,
    missingQuestions.length ? `后台发现的潜在缺口：${missingQuestions.slice(0, 2).join('；')}` : ''
  ]
    .filter(Boolean)
    .join('\n\n')
}

function toError(error: unknown): Error {
  if (error instanceof Error) {
    return error
  }

  if (typeof error === 'string') {
    return new Error(error)
  }

  return new Error(JSON.stringify(error))
}
