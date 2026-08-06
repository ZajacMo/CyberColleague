import { type ChildProcessWithoutNullStreams, spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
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
import { CyberColleagueManagedExecutor, type ManagedExecutionOptions } from './cybercolleague/ManagedExecutor'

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

type IntakeFinalizeResult = {
  reply?: unknown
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

const DEFAULT_REQUEST_TIMEOUT_MS = 60_000
const LONG_REQUEST_TIMEOUT_MS = 300_000
const LIVE_VOICE_REQUEST_TIMEOUT_MS = 30_000
const BACKGROUND_INTAKE_TIMEOUT_MS = 15_000
const FINAL_INTAKE_TIMEOUT_MS = 45_000

type IntakeSegment = {
  number: number
  text: string
}

type ManagedExecutor = {
  execute(message: string, options?: ManagedExecutionOptions): Promise<string>
}

@Injectable('CyberColleagueService')
@ServicePhase(Phase.WhenReady)
export class CyberColleagueService extends BaseService {
  private process: ChildProcessWithoutNullStreams | null = null
  private nextId = 1
  private stdoutBuffer = ''
  private pending = new Map<number, PendingRequest>()
  private activeExecution: Promise<unknown> | null = null
  private intakeAnalysisWorker: Promise<void> | null = null
  private intakePendingSegments: IntakeSegment[] = []
  private intakeSegments: IntakeSegment[] = []
  private intakeGeneration = 0
  private intakeFinalizing = false
  private intakeSegmentCount = 0

  constructor(
    private readonly requestTimeoutMs: number = resolveRequestTimeoutMs(),
    private readonly managedExecutor: ManagedExecutor = new CyberColleagueManagedExecutor(),
    private readonly desktopCapture: (workspace: string) => Promise<DesktopCaptureResult> = capturePrimaryDesktop,
    private readonly sharedFrameSave: (
      workspace: string,
      frame: SharedDesktopFrame
    ) => Promise<DesktopCaptureResult> = saveSharedDesktopFrame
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
      const bridgeProcess = spawn(command, args, {
        cwd,
        windowsHide: true,
        env: {
          ...process.env,
          PYTHONUNBUFFERED: '1'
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
    if (method === 'voice_capture_start') return this.startLiveIntake(sessionKey)
    if (method === 'voice_capture_poll') return this.pollLiveIntake(sessionKey)
    if (method === 'voice_capture_stop') return this.stopLiveIntake(sessionKey)
    if (method === 'intake_finalize') return this.finalizeLiveIntake(sessionKey)
    return this.send(method, params, undefined, sessionKey)
  }

  private async startLiveIntake(sessionKey?: string): Promise<unknown> {
    this.intakeGeneration += 1
    this.intakeAnalysisWorker = null
    this.intakePendingSegments = []
    this.intakeSegments = []
    this.intakeFinalizing = false
    this.intakeSegmentCount = 0
    return await this.send('voice_capture_start', undefined, undefined, sessionKey)
  }

  private async pollLiveIntake(sessionKey?: string): Promise<unknown> {
    const result = await this.send('voice_capture_poll', undefined, undefined, sessionKey)
    this.enqueueIntakeSegments(result)
    return result
  }

  private async stopLiveIntake(sessionKey?: string): Promise<unknown> {
    const result = await this.send('voice_capture_stop', undefined, undefined, sessionKey)
    // The final speech segment is included verbatim in the final synthesis.
    // Starting another silent model turn here would only make the user wait
    // for the same content to be understood twice.
    this.enqueueIntakeSegments(result, false)
    return result
  }

  private enqueueIntakeSegments(result: unknown, analyzeInBackground = true): void {
    const rawSegments = isRecord(result) ? result.segments : undefined
    const segments = Array.isArray(rawSegments)
      ? rawSegments.filter((item): item is string => typeof item === 'string' && Boolean(item.trim()))
      : []

    for (const segment of segments) {
      const segmentNumber = ++this.intakeSegmentCount
      const intakeSegment = { number: segmentNumber, text: segment.trim() }
      this.intakeSegments.push(intakeSegment)
      if (analyzeInBackground) this.intakePendingSegments.push(intakeSegment)
    }
    if (analyzeInBackground) this.startIntakeAnalysisWorker()
  }

  private async finalizeLiveIntake(sessionKey?: string): Promise<unknown> {
    this.intakeFinalizing = true
    // Any segments still queued behind the active background turn are already
    // present in intakeSegments and will be included in the final prompt.
    this.intakePendingSegments = []
    await this.intakeAnalysisWorker

    const reply = (
      await this.managedExecutor.execute(finalIntakePrompt(this.intakeSegments), {
        timeoutMs: FINAL_INTAKE_TIMEOUT_MS,
        effort: 'low',
        thinking: { type: 'disabled' }
      })
    ).trim()
    if (!reply) {
      throw new Error('模型没有返回信息摄取总结，请检查模型服务后重试。')
    }
    const result = (await this.send('intake_finalize', { reply }, undefined, sessionKey)) as IntakeFinalizeResult
    return { ...result, reply: typeof result.reply === 'string' && result.reply.trim() ? result.reply : reply }
  }

  private startIntakeAnalysisWorker(): void {
    if (this.intakeAnalysisWorker || this.intakeFinalizing || this.intakePendingSegments.length === 0) return
    const generation = this.intakeGeneration
    const worker = this.runIntakeAnalysisWorker(generation).finally(() => {
      if (this.intakeAnalysisWorker !== worker) return
      this.intakeAnalysisWorker = null
      if (!this.intakeFinalizing && this.intakePendingSegments.length > 0) this.startIntakeAnalysisWorker()
    })
    this.intakeAnalysisWorker = worker
  }

  private async runIntakeAnalysisWorker(generation: number): Promise<void> {
    while (generation === this.intakeGeneration && !this.intakeFinalizing && this.intakePendingSegments.length > 0) {
      const batch = this.intakePendingSegments.splice(0)
      try {
        await this.managedExecutor.execute(backgroundIntakePrompt(batch), {
          timeoutMs: BACKGROUND_INTAKE_TIMEOUT_MS,
          effort: 'low',
          thinking: { type: 'disabled' }
        })
      } catch (error) {
        const cause = toError(error)
        logger.error(
          `Background intake analysis failed for segments ${batch.map((item) => item.number).join(', ')}: ${cause.message}`,
          cause
        )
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
    if (method.startsWith('voice_capture_')) return Math.min(this.requestTimeoutMs, LIVE_VOICE_REQUEST_TIMEOUT_MS)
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

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function backgroundIntakePrompt(segments: IntakeSegment[]): string {
  const first = segments[0]?.number ?? 0
  const last = segments.at(-1)?.number ?? first
  return [
    '[CyberColleague live intake — silent background turn]',
    `These are speech segment(s) ${first}${last === first ? '' : `-${last}`}:`,
    ...segments.map((segment) => `${segment.number}. ${segment.text}`),
    '',
    'The user is still speaking. Do not answer, acknowledge, ask a question, or start execution.',
    'Do not call tools in this background turn. Maintain a compact understanding from these segments and prior intake turns.',
    'Your entire final output for this background turn must be exactly: [INTAKE_STORED]'
  ].join('\n')
}

function finalIntakePrompt(segments: IntakeSegment[]): string {
  return [
    '[CyberColleague live intake — first visible response]',
    `The user has ended a live handoff containing ${segments.length} speech segment(s).`,
    'Complete speech transcript:',
    ...segments.map((segment) => `${segment.number}. ${segment.text}`),
    '',
    'Read the complete shared brain, all live speech segments, and the latest screen/material observations.',
    'Now synthesize the whole project rather than responding to only the last segment.',
    'Reply in concise natural Chinese as a real colleague: first summarize your understanding in 1-2 sentences,',
    'then ask only 2-4 missing questions whose answers materially affect the work.',
    'Do not mention prompts, segmentation, background processing, agents, internal memory, or checklists.',
    'Do not say “我在听，你继续”, and do not start executing yet.'
  ].join('\n')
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
