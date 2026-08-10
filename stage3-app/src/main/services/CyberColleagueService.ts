import { type ChildProcessWithoutNullStreams, spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { mkdir, stat, unlink, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { application } from '@application'
import { loggerService } from '@logger'
import { BaseService, Injectable, Phase, ServicePhase } from '@main/core/lifecycle'
import { systemOcrService } from '@main/services/ocr/builtin/SystemOcrService'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { IpcChannel } from '@shared/IpcChannel'
import { FILE_TYPE, type ImageFileMetadata } from '@types'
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

export function resolveBridgeEnvFile(cwd: string = resolveBridgeCwd()): string {
  if (process.env.CYBERCOLLEAGUE_ENV_FILE) return process.env.CYBERCOLLEAGUE_ENV_FILE

  const privateEnv = path.join(resolveBridgeStateDir(), 'runtime.env')
  return existsSync(privateEnv) ? privateEnv : path.join(cwd, '.env')
}

const DEFAULT_REQUEST_TIMEOUT_MS = 60_000
const LONG_REQUEST_TIMEOUT_MS = 300_000
const MANAGED_EXECUTION_TIMEOUT_MS = 30 * 60_000
const LIVE_VOICE_REQUEST_TIMEOUT_MS = 120_000

type ManagedExecutor = {
  execute(
    message: string,
    options?: { timeoutMs?: number; effort?: 'low'; thinking?: { type: 'disabled' }; newSession?: boolean }
  ): Promise<string>
  beginTask?: () => void
  cancel?: () => boolean
}

type IntakeExecutionState = {
  execution_id: string
  status: 'starting' | 'running' | 'completed' | 'failed' | 'cancelled'
  started_at: string
  updated_at: string
  reply?: string
  error?: string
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
  private intakeExecution: IntakeExecutionState | null = null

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
    ) => Promise<SavedMicrophoneAudio> = saveSharedMicrophoneAudio,
    private readonly desktopTextExtract: (imagePath: string) => Promise<string> = extractSystemScreenText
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
          PYTHONUNBUFFERED: '1',
          CYBERCOLLEAGUE_ENV_FILE: resolveBridgeEnvFile(cwd)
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
    if (method === 'voice_capture_chunk') return this.ingestMicrophoneAudio(params, sessionKey, 'voice_capture_chunk')
    if (method === 'intake_answer_chunk') return this.ingestMicrophoneAudio(params, sessionKey, 'intake_answer_chunk')
    if (method === 'intake_finalize') return this.finalizeIntake(params, sessionKey)
    if (method === 'intake_execute') return this.startIntakeExecution(sessionKey)
    if (method === 'intake_execution_status') return Promise.resolve(this.intakeExecutionStatus())
    if (method === 'intake_execution_cancel') return Promise.resolve(this.cancelIntakeExecution())
    if (method === 'brain_reset') {
      this.cancelIntakeExecution()
      this.managedExecutor.beginTask?.()
    }
    return this.send(method, params, undefined, sessionKey)
  }

  private finalizeIntake(params: unknown, sessionKey?: string): Promise<unknown> {
    const explicitReply = isRecord(params) && typeof params.reply === 'string' ? params.reply.trim() : ''
    const result = explicitReply
      ? this.send('intake_finalize', { reply: explicitReply }, undefined, sessionKey)
      : this.send('intake_finalize', undefined, undefined, sessionKey)
    // After intake is finalized, sync extracted tasks from the Python
    // TaskStore to the native desktop task scheduler so the user
    // can get scheduled runs from anything they committed to in speech.
    result
      .then(() => {
        this.syncTasksFromBridge('managed', sessionKey).catch(() => {})
      })
      .catch(() => {})
    return result
  }

  private startIntakeExecution(sessionKey?: string): Promise<unknown> {
    if (this.intakeExecution && ['starting', 'running'].includes(this.intakeExecution.status)) {
      return Promise.resolve({ ...this.intakeExecution })
    }

    const now = new Date().toISOString()
    const executionId = randomUUID()
    this.intakeExecution = {
      execution_id: executionId,
      status: 'starting',
      started_at: now,
      updated_at: now
    }

    void this.runIntakeExecution(executionId, sessionKey).catch((error) => {
      const cause = toError(error)
      logger.error('CyberColleague intake execution failed', cause)
      this.updateIntakeExecution(executionId, {
        status: 'failed',
        error: cause.message
      })
    })

    return Promise.resolve({ ...this.intakeExecution })
  }

  private async runIntakeExecution(executionId: string, sessionKey?: string): Promise<void> {
    const handoff = await this.send('brain_handoff', undefined, undefined, sessionKey)
    if (!this.isIntakeExecutionActive(executionId)) return
    const goal = isRecord(handoff) && typeof handoff.goal === 'string' ? handoff.goal.trim() : ''
    if (!goal) throw new Error('还没有可执行的任务目标，请先完成信息摄取。')
    const agentContext =
      isRecord(handoff) && typeof handoff.agent_context === 'string'
        ? handoff.agent_context.trim().slice(0, 20_000)
        : ''

    const message = [
      '这是一个全新的赛博同事任务，不要沿用其他任务的目标或上下文。',
      `当前任务目标：${goal}`,
      '用户的语音、屏幕材料和阶段一理解已保存在共享大脑中。',
      '优先使用共享大脑中已经提取的屏幕文字；不要用 Bash 反复检查截图格式。',
      agentContext ? `阶段一共享任务摘要：\n${agentContext}` : '',
      '立即调用 mcp__cybercolleague__collaboration_tick，并按照它返回的唯一下一步开始执行。',
      '不要重新询问已经提供的信息；只有真正阻塞或涉及付费、发布、删除等高风险操作时才询问。',
      '完成后不要复述任务内容、执行过程或文档正文，最终只回复“任务已完成。”。'
    ]
      .filter(Boolean)
      .join('\n')

    this.updateIntakeExecution(executionId, { status: 'running' })
    const reply = (
      await this.managedExecutor.execute(message, {
        newSession: true,
        timeoutMs: MANAGED_EXECUTION_TIMEOUT_MS
      })
    ).trim()
    if (!this.isIntakeExecutionActive(executionId)) return
    if (!reply) throw new Error('模型没有返回内容，请检查模型服务后重试。')
    const visibleReply = compactExecutionReply(reply)
    await this.send('execution_reply_record', { reply: visibleReply }, undefined, sessionKey)
    this.updateIntakeExecution(executionId, { status: 'completed', reply: visibleReply })
  }

  private intakeExecutionStatus(): IntakeExecutionState | { status: 'idle' } {
    return this.intakeExecution ? { ...this.intakeExecution } : { status: 'idle' }
  }

  private isIntakeExecutionActive(executionId: string): boolean {
    return Boolean(
      this.intakeExecution?.execution_id === executionId &&
        ['starting', 'running'].includes(this.intakeExecution.status)
    )
  }

  private cancelIntakeExecution(): IntakeExecutionState | { status: 'idle' } {
    const current = this.intakeExecution
    if (!current || !['starting', 'running'].includes(current.status)) {
      return this.intakeExecutionStatus()
    }

    this.managedExecutor.cancel?.()
    this.updateIntakeExecution(current.execution_id, { status: 'cancelled' })
    return { ...this.intakeExecution! }
  }

  private updateIntakeExecution(
    executionId: string,
    update: Pick<IntakeExecutionState, 'status'> & Partial<Pick<IntakeExecutionState, 'reply' | 'error'>>
  ): void {
    if (!this.intakeExecution || this.intakeExecution.execution_id !== executionId) return
    if (this.intakeExecution.status === 'cancelled' && update.status !== 'cancelled') return
    this.intakeExecution = {
      ...this.intakeExecution,
      ...update,
      updated_at: new Date().toISOString()
    }
  }

  private async testDesktopCapture(sessionKey?: string): Promise<unknown> {
    const capture = await this.desktopCapture(resolveBridgeStateDir())
    const ocrText = await this.extractDesktopText(capture.path)
    const observation = await this.send(
      'ingest_desktop_capture',
      {
        path: capture.path,
        capture_dir: path.join(resolveBridgeStateDir(), 'conversation-captures'),
        width: capture.width,
        height: capture.height,
        ocr_text: ocrText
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
    const ocrText = await this.extractDesktopText(capture.path)
    const observation = await this.send(
      'ingest_desktop_capture',
      {
        path: capture.path,
        capture_dir: path.join(resolveBridgeStateDir(), 'conversation-captures'),
        width: capture.width,
        height: capture.height,
        ocr_text: ocrText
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

  private async extractDesktopText(imagePath: string): Promise<string> {
    try {
      return (await this.desktopTextExtract(imagePath)).trim().slice(0, 12_000)
    } catch (error) {
      logger.warn('System OCR failed for a CyberColleague desktop frame', {
        imagePath,
        error: error instanceof Error ? error.message : String(error)
      })
      return ''
    }
  }

  private async ingestMicrophoneAudio(
    params: unknown,
    sessionKey: string | undefined,
    bridgeMethod: 'voice_capture_chunk' | 'intake_answer_chunk'
  ): Promise<unknown> {
    if (!isSharedMicrophoneAudio(params)) throw new Error('Shared microphone audio payload is invalid')
    const audio = await this.microphoneAudioSave(resolveBridgeStateDir(), params)
    const captureId = params.capture_id?.trim()
    try {
      return await this.send(
        bridgeMethod,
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
    this.cancelIntakeExecution()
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

  /**
   * Pull pending tasks from the Python TaskStore and create native
   * desktop scheduled tasks. Called after intake finalize and
   * periodically to keep the SchedulerService in sync with what the
   * LLM extracted from conversations.
   */
  async syncTasksFromBridge(agentId: string, sessionKey?: string): Promise<number> {
    try {
      const result = (await this.request('task_pending', undefined, sessionKey)) as {
        tasks?: Array<{
          task_id: string
          description: string
          schedule: string
          repeat: string
          trigger: string
        }>
      }
      const tasks = result?.tasks ?? []
      if (!tasks.length) return 0

      const { agentTaskService } = await import('@data/services/AgentTaskService')
      const { schedulerService } = await import('./agents/services/SchedulerService')
      let created = 0

      for (const task of tasks) {
        // Skip tasks already synced (by description match)
        const existing = await agentTaskService.listTasks(agentId)
        if (existing.tasks.some((t) => t.prompt?.includes(task.description.slice(0, 40)))) {
          continue
        }

        const scheduleType = task.schedule.includes('every') || task.repeat ? 'interval' : 'cron'
        const scheduleValue = task.schedule || task.repeat || 'daily'
        await agentTaskService.createTask(agentId, {
          name: task.description.slice(0, 60),
          prompt: task.description,
          scheduleType,
          scheduleValue
        })
        // Also mark as synced in Python TaskStore
        await this.request('task_mark_done', { task_id: task.task_id }, sessionKey).catch(() => {})
        created++
      }

      if (created > 0) {
        void schedulerService.syncScheduler()
        logger.info('Synced tasks from bridge to scheduler', { agentId, created })
      }
      return created
    } catch (error) {
      logger.warn('Failed to sync tasks from bridge', {
        error: error instanceof Error ? error.message : String(error)
      })
      return 0
    }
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

export async function extractSystemScreenText(imagePath: string): Promise<string> {
  const fileStats = await stat(imagePath)
  const file: ImageFileMetadata = {
    id: imagePath,
    name: path.basename(imagePath),
    origin_name: path.basename(imagePath),
    path: imagePath,
    size: fileStats.size,
    ext: path.extname(imagePath).toLowerCase(),
    type: FILE_TYPE.IMAGE,
    created_at: new Date(fileStats.birthtimeMs || fileStats.ctimeMs).toISOString(),
    count: 1
  }
  return (await systemOcrService.ocr(file)).text
}

export function compactExecutionReply(reply: string): string {
  const normalized = reply.replace(/\r\n/g, '\n').trim()
  if (/任务(?:已经|已)?完成|已(?:经)?在.+(?:生成|保存)|task completed/i.test(normalized)) {
    return '任务已完成。'
  }

  // A non-completion response can contain a genuine blocker. Keep it visible,
  // but never let internal execution narration flood the collaboration chat.
  const firstParagraph =
    normalized
      .split(/\n\s*\n/)[0]
      ?.replace(/\s+/g, ' ')
      .trim() ?? ''
  if (!firstParagraph) return '任务处理结束。'
  return firstParagraph.length <= 160 ? firstParagraph : `${firstParagraph.slice(0, 159)}…`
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

function toError(error: unknown): Error {
  if (error instanceof Error) {
    return error
  }

  if (typeof error === 'string') {
    return new Error(error)
  }

  return new Error(JSON.stringify(error))
}
