import { type ChildProcessWithoutNullStreams, spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { mkdir, readFile, rename, stat, unlink, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { application } from '@application'
import { loggerService } from '@logger'
import { BaseService, Injectable, Phase, ServicePhase } from '@main/core/lifecycle'
import { systemOcrService } from '@main/services/ocr/builtin/SystemOcrService'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY, type DoubaoVoiceEvent } from '@shared/cybercolleague'
import { IpcChannel } from '@shared/IpcChannel'
import { FILE_TYPE, type ImageFileMetadata } from '@types'
import { BrowserWindow, desktopCapturer, screen, session, type WebContents, webContents } from 'electron'

import {
  capturePrimaryDesktop,
  type DesktopCaptureResult,
  saveSharedDesktopFrame,
  type SharedDesktopFrame
} from '../mcpServers/cybercolleagueScreenCapture'
import { DoubaoVoiceSession } from './cybercolleague/DoubaoVoiceSession'
import { CyberColleagueManagedExecutor } from './cybercolleague/ManagedExecutor'

const logger = loggerService.withContext('CyberColleagueService')

type PendingRequest = {
  resolve: (value: unknown) => void
  reject: (error: Error) => void
  onChunk?: (chunk: string) => void
  timer: NodeJS.Timeout
}

type ActiveDoubaoVoice = {
  sender: WebContents
  session: DoubaoVoiceSession
  latestCaptureId: string
  speechCaptureId: string
  precedingReply: string
  writes: Promise<void>
  onDestroyed: () => void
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

export function resolveRuntimeConfigFile(): string {
  return path.join(resolveBridgeStateDir(), 'runtime-config.json')
}

export function resolvePrivateRuntimeEnvFile(): string {
  return path.join(resolveBridgeStateDir(), 'runtime.env')
}

export function resolveBridgeEnvFile(cwd: string = resolveBridgeCwd()): string {
  if (process.env.CYBERCOLLEAGUE_ENV_FILE) return process.env.CYBERCOLLEAGUE_ENV_FILE

  const privateEnv = resolvePrivateRuntimeEnvFile()
  return existsSync(privateEnv) ? privateEnv : path.join(cwd, '.env')
}

const DEFAULT_REQUEST_TIMEOUT_MS = 60_000
const LONG_REQUEST_TIMEOUT_MS = 300_000
const MANAGED_EXECUTION_TIMEOUT_MS = 30 * 60_000
const MANAGED_EXECUTION_MAX_CYCLES = 100
const MANAGED_EXECUTION_MAX_STALLED_CYCLES = 3
const LIVE_VOICE_REQUEST_TIMEOUT_MS = 120_000

type ManagedExecutor = {
  execute(
    message: string,
    options?: { timeoutMs?: number; effort?: 'low'; thinking?: { type: 'disabled' }; newSession?: boolean }
  ): Promise<string>
  beginTask?: (taskId?: string) => void
  cancel?: () => boolean
  inspectExecutionModels?: () => Promise<unknown>
}

type IntakeExecutionState = {
  execution_id: string
  status: 'starting' | 'running' | 'waiting_for_user' | 'completed' | 'failed' | 'cancelled'
  started_at: string
  updated_at: string
  reply?: string
  error?: string
  question?: string
  question_id?: string
  session_key?: string
  cycle?: number
  current_action?: string
  last_directive_fingerprint?: string
  stalled_cycles?: number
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
  private doubao?: ActiveDoubaoVoice
  private process: ChildProcessWithoutNullStreams | null = null
  private nextId = 1
  private stdoutBuffer = ''
  private pending = new Map<number, PendingRequest>()
  private activeExecution: Promise<unknown> | null = null
  private intakeExecution: IntakeExecutionState | null = null
  private intakeExecutionLoaded = false
  private intakeExecutionWrite: Promise<void> = Promise.resolve()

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
    session.defaultSession.setDisplayMediaRequestHandler?.((request, callback) => {
      // Electron 41's declaration omits null, which the runtime accepts to deny capture.
      const reply = callback as (streams: Electron.Streams | null) => void
      const respond = (streams: Electron.Streams | null) => {
        try {
          reply(streams)
        } catch (error) {
          logger.warn('Could not respond to the display capture request', toError(error))
        }
      }
      if (!request.userGesture) {
        respond(null)
        return
      }
      void desktopCapturer
        .getSources({ types: ['screen'], thumbnailSize: { width: 0, height: 0 } })
        .then((sources) => {
          const contents = request.frame ? webContents.fromFrame(request.frame) : undefined
          const window = contents ? BrowserWindow.fromWebContents(contents) : null
          const display = window ? screen.getDisplayMatching(window.getBounds()) : screen.getPrimaryDisplay()
          const displayId = String(display.id)
          const source =
            sources.find((item) => item.display_id === displayId) || sources.find((item) => !item.display_id)
          logger.info('Selected the intake workbench display', { displayId, sourceFound: Boolean(source) })
          respond(source ? { video: source } : null)
        })
        .catch((error) => {
          const cause = toError(error)
          logger.error(`Failed to start desktop sharing: ${cause.message}`, cause)
          respond(null)
        })
    })
    this.ipcHandle(IpcChannel.CyberColleague_DoubaoStart, (event) => this.startDoubaoVoice(event.sender))
    this.ipcOn(IpcChannel.CyberColleague_DoubaoAudio, (event, frame: unknown) => {
      const active = this.doubao
      if (active?.sender === event.sender && frame instanceof Uint8Array) {
        active.session.append(frame)
      }
    })
    this.ipcHandle(IpcChannel.CyberColleague_DoubaoStop, (event) => this.stopDoubaoVoice(event.sender))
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

  private async startDoubaoVoice(sender: WebContents): Promise<boolean> {
    const envMap = await readDotEnvMap(resolvePrivateRuntimeEnvFile())
    const apiKey = (process.env.CYBERCOLLEAGUE_DOUBAO_API_KEY || envMap.CYBERCOLLEAGUE_DOUBAO_API_KEY || '').trim()
    if (!apiKey) return false
    if (this.doubao) throw new Error('已有一个豆包实时语音会话。')

    const onDestroyed = () => void this.stopDoubaoVoice(sender).catch(() => undefined)
    const active: ActiveDoubaoVoice = {
      sender,
      session: new DoubaoVoiceSession(apiKey, (event) => this.receiveDoubaoVoice(active, event)),
      latestCaptureId: '',
      speechCaptureId: '',
      precedingReply: '',
      writes: Promise.resolve(),
      onDestroyed
    }
    this.doubao = active
    sender.once('destroyed', onDestroyed)
    try {
      await active.session.start()
      if (this.doubao !== active || sender.isDestroyed()) {
        throw new Error('豆包实时语音摄取未能启动。')
      }
      return true
    } catch (error) {
      await this.stopDoubaoVoice(sender)
      throw error
    }
  }

  private receiveDoubaoVoice(active: ActiveDoubaoVoice, event: DoubaoVoiceEvent): void {
    if (this.doubao !== active) return
    const notify = (message: DoubaoVoiceEvent) => {
      if (!active.sender.isDestroyed()) active.sender.send(IpcChannel.CyberColleague_DoubaoEvent, message)
    }
    if (event.type === 'speech-start') active.speechCaptureId = active.latestCaptureId
    if (event.type !== 'transcript' && event.type !== 'reply') {
      notify(event)
      return
    }

    const captureId = active.speechCaptureId || active.latestCaptureId
    const precedingReply = active.precedingReply
    if (event.type === 'reply') active.precedingReply = event.text
    else {
      active.speechCaptureId = ''
      active.precedingReply = ''
    }
    active.writes = active.writes
      .then(async () => {
        if (this.doubao !== active) return
        if (event.type === 'reply') {
          await this.send('voice_capture_reply', { text: event.text }, undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
        } else {
          await this.send(
            'voice_capture_transcript',
            { text: event.text, capture_id: captureId, preceding_reply: precedingReply },
            undefined,
            CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
          )
        }
        notify(event)
      })
      .catch(() => {
        notify({ type: 'error', message: '豆包语音已转写，但未能保存到当前任务。' })
      })
  }

  private async stopDoubaoVoice(sender: WebContents): Promise<void> {
    const active = this.doubao
    if (!active || active.sender !== sender) return
    try {
      await active.session.stop()
      await active.writes
    } finally {
      sender.removeListener('destroyed', active.onDestroyed)
      if (this.doubao === active) this.doubao = undefined
    }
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
          PYTHONUTF8: '1',
          PYTHONIOENCODING: 'utf-8',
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
    if (method === 'setup_status') return this.getSetupStatus()
    if (method === 'setup_configure') return this.configureSetup(params)
    if (method === 'sample_task_load') return this.loadSampleTask(params, sessionKey)
    if (method === 'sample_task_resolve') return this.resolveSampleTask(params, sessionKey)
    if (method === 'desktop_capture_test') return this.testDesktopCapture(sessionKey)
    if (method === 'desktop_frame_ingest') return this.ingestSharedDesktopFrame(params, sessionKey)
    if (method === 'voice_capture_chunk') return this.ingestMicrophoneAudio(params, sessionKey, 'voice_capture_chunk')
    if (method === 'intake_answer_chunk') return this.ingestMicrophoneAudio(params, sessionKey, 'intake_answer_chunk')
    if (method === 'execution_answer_chunk')
      return this.ingestMicrophoneAudio(params, sessionKey, 'execution_answer_chunk')
    if (method === 'conversation_voice_chunk')
      return this.ingestMicrophoneAudio(params, sessionKey, 'conversation_voice_chunk')
    if (method === 'intake_finalize') return this.finalizeIntake(params, sessionKey)
    if (method === 'intake_execute') return this.startIntakeExecution(sessionKey)
    if (method === 'intake_execution_answer') return this.answerIntakeExecution(params, sessionKey)
    if (method === 'intake_execution_status') return this.restoreIntakeExecutionStatus(sessionKey)
    if (method === 'intake_execution_cancel') return Promise.resolve(this.cancelIntakeExecution())
    if (method === 'brain_reset') {
      this.cancelIntakeExecution()
      this.managedExecutor.beginTask?.()
    }
    return this.send(method, params, undefined, sessionKey)
  }

  private async getSetupStatus(): Promise<Record<string, unknown>> {
    let bridgeReady = false
    let runtimeStatus: Record<string, unknown> = {}
    try {
      const response = await this.send('runtime_status')
      bridgeReady = true
      if (isRecord(response)) runtimeStatus = response
    } catch {
      bridgeReady = false
    }

    const privateEnv = await readDotEnvMap(resolvePrivateRuntimeEnvFile())
    const hasDoubao = Boolean(
      (process.env.CYBERCOLLEAGUE_DOUBAO_API_KEY || privateEnv.CYBERCOLLEAGUE_DOUBAO_API_KEY || '').trim()
    )
    const intakeLlm = isRecord(runtimeStatus.intake_llm) ? runtimeStatus.intake_llm : {}
    const voiceAsr = isRecord(runtimeStatus.voice_asr) ? runtimeStatus.voice_asr : {}

    let executionInspection: Record<string, unknown> = {
      configured: false,
      selectedModelId: '',
      selectedDisplayName: '',
      pinnedModelId: null,
      driftError: '',
      availableModels: []
    }
    try {
      const inspected = await this.managedExecutor.inspectExecutionModels?.()
      if (isRecord(inspected)) executionInspection = inspected
    } catch {
      // Keep setup status non-fatal even when provider service is still warming up.
    }

    return {
      bridge_ready: bridgeReady,
      intake_model: {
        configured: Boolean(intakeLlm.configured),
        provider: typeof intakeLlm.provider === 'string' ? intakeLlm.provider : '',
        model: typeof intakeLlm.model === 'string' ? intakeLlm.model : '',
        base_url: typeof intakeLlm.base_url === 'string' ? intakeLlm.base_url : ''
      },
      voice_input: {
        configured: Boolean(hasDoubao || voiceAsr.configured),
        mode: hasDoubao ? 'doubao_realtime' : voiceAsr.configured ? 'cloud_whisper' : 'unconfigured',
        model: hasDoubao ? 'Doubao-Seeduplex' : typeof voiceAsr.model === 'string' ? voiceAsr.model : ''
      },
      execution_model: executionInspection
    }
  }

  private async configureSetup(params: unknown): Promise<Record<string, unknown>> {
    const payload = isRecord(params) ? params : {}
    const stateDir = resolveBridgeStateDir()
    await mkdir(stateDir, { recursive: true, mode: 0o700 })

    if ('executionModelId' in payload) {
      const pinned = typeof payload.executionModelId === 'string' ? payload.executionModelId.trim() : ''
      const configPath = resolveRuntimeConfigFile()
      const tempConfigPath = `${configPath}.${process.pid}.tmp`
      await writeFile(
        tempConfigPath,
        JSON.stringify({ executionModelId: pinned || null }, null, 2),
        { encoding: 'utf8', mode: 0o600 }
      )
      await rename(tempConfigPath, configPath)
    }

    const preset = typeof payload.preset === 'string' ? payload.preset.trim().toLowerCase() : ''
    const apiKey = typeof payload.apiKey === 'string' ? payload.apiKey.trim() : ''
    const baseUrl = typeof payload.baseUrl === 'string' ? payload.baseUrl.trim() : ''
    const intakeModel = typeof payload.intakeModel === 'string' ? payload.intakeModel.trim() : ''
    const asrApiKey = typeof payload.asrApiKey === 'string' ? payload.asrApiKey.trim() : ''
    const asrBaseUrl = typeof payload.asrBaseUrl === 'string' ? payload.asrBaseUrl.trim() : ''
    const asrModel = typeof payload.asrModel === 'string' ? payload.asrModel.trim() : ''
    const doubaoApiKey = typeof payload.doubaoApiKey === 'string' ? payload.doubaoApiKey.trim() : ''

    if (apiKey || asrApiKey || doubaoApiKey) {
      const envPath = resolvePrivateRuntimeEnvFile()
      const existing = await readDotEnvMap(envPath)
      if (apiKey) {
        if (preset === 'kimi') {
          existing.LLM_PROVIDER = 'kimi'
          existing.KIMI_API_KEY = apiKey
          existing.LLM_BASE_URL = baseUrl || 'https://api.kimi.com/coding/v1'
          existing.LLM_MODEL = intakeModel || 'kimi-for-coding'
        } else if (preset === 'openai') {
          existing.LLM_PROVIDER = 'openai'
          existing.LLM_OPENAI_API_KEY = apiKey
          existing.LLM_OPENAI_BASE_URL = baseUrl || 'https://api.openai.com/v1'
          existing.LLM_OPENAI_MODEL = intakeModel || 'gpt-4o'
          existing.ASR_PROVIDER = 'openai'
          existing.ASR_API_KEY = asrApiKey || apiKey
          existing.ASR_BASE_URL = asrBaseUrl || baseUrl || 'https://api.openai.com/v1'
          existing.ASR_MODEL = asrModel || 'whisper-1'
        } else {
          existing.LLM_PROVIDER = 'openai'
          existing.LLM_OPENAI_API_KEY = apiKey
          existing.LLM_OPENAI_BASE_URL = baseUrl || 'https://api.groq.com/openai/v1'
          existing.LLM_OPENAI_MODEL = intakeModel || 'meta-llama/llama-4-scout-17b-16e-instruct'
          existing.ASR_PROVIDER = 'openai'
          existing.ASR_API_KEY = asrApiKey || apiKey
          existing.ASR_BASE_URL = asrBaseUrl || baseUrl || 'https://api.groq.com/openai/v1'
          existing.ASR_MODEL = asrModel || 'whisper-large-v3'
        }
      }
      if (asrApiKey && (!apiKey || preset === 'kimi')) {
        existing.ASR_PROVIDER = 'openai'
        existing.ASR_API_KEY = asrApiKey
        existing.ASR_BASE_URL = asrBaseUrl || 'https://api.groq.com/openai/v1'
        existing.ASR_MODEL = asrModel || 'whisper-large-v3'
      }
      if (doubaoApiKey) {
        existing.CYBERCOLLEAGUE_DOUBAO_API_KEY = doubaoApiKey
      }
      const tempEnvPath = `${envPath}.${process.pid}.tmp`
      await writeFile(tempEnvPath, serializeDotEnvMap(existing), { encoding: 'utf8', mode: 0o600 })
      await rename(tempEnvPath, envPath)
      await this.send('reload_runtime_config', { env_file: envPath }).catch((error) => {
        logger.warn('Could not hot-reload Python bridge settings after setup_configure', {
          error: error instanceof Error ? error.message : String(error)
        })
      })
    }

    return await this.getSetupStatus()
  }

  private async loadSampleTask(params: unknown, sessionKey?: string): Promise<unknown> {
    this.cancelIntakeExecution()
    this.managedExecutor.beginTask?.()
    const payload = isRecord(params) ? params : {}
    const locale = typeof payload.locale === 'string' && payload.locale.trim() ? payload.locale.trim() : 'zh'
    const sampleDir = path.join(resolveBridgeCwd(), 'examples', 'conflict-audit-demo')
    return await this.send('load_sample_task', { locale, sample_dir: sampleDir }, undefined, sessionKey)
  }

  private async resolveSampleTask(params: unknown, sessionKey?: string): Promise<unknown> {
    const payload = isRecord(params) ? params : {}
    const choice = typeof payload.choice === 'string' && payload.choice.trim() ? payload.choice.trim() : 'hybrid'
    const locale = typeof payload.locale === 'string' && payload.locale.trim() ? payload.locale.trim() : 'zh'
    const outputDir = path.join(resolveBridgeStateDir(), 'sample-deliverables')
    return await this.send(
      'resolve_sample_task',
      { choice, locale, output_dir: outputDir },
      undefined,
      sessionKey
    )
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
    if (this.intakeExecution && ['starting', 'running', 'waiting_for_user'].includes(this.intakeExecution.status)) {
      return Promise.resolve({ ...this.intakeExecution })
    }

    const now = new Date().toISOString()
    const executionId = randomUUID()
    this.intakeExecutionLoaded = true
    this.intakeExecution = {
      execution_id: executionId,
      status: 'starting',
      started_at: now,
      updated_at: now,
      session_key: sessionKey
    }
    // Bind the managed runtime to the persisted execution id. This gives a
    // long-running task the same isolated workspace after an app restart and
    // forces a clean model session instead of accidentally attaching to the
    // most recently used task.
    this.managedExecutor.beginTask?.(executionId)
    this.persistIntakeExecution()

    void this.runIntakeExecution(executionId, sessionKey, { newSession: true }).catch((error) => {
      const cause = toError(error)
      logger.error('CyberColleague intake execution failed', cause)
      this.updateIntakeExecution(executionId, {
        status: 'failed',
        error: cause.message
      })
    })

    return Promise.resolve({ ...this.intakeExecution })
  }

  private async runIntakeExecution(
    executionId: string,
    sessionKey?: string,
    options: { newSession: boolean; answer?: string } = { newSession: true }
  ): Promise<void> {
    let newSession = options.newSession
    let answer = options.answer
    let continuation = ''
    let cycle = Math.max(0, this.intakeExecution?.cycle ?? 0)
    let lastDirectiveFingerprint = this.intakeExecution?.last_directive_fingerprint ?? ''
    let stalledCycles = Math.max(0, this.intakeExecution?.stalled_cycles ?? 0)
    let firstCycle = true

    while (cycle < MANAGED_EXECUTION_MAX_CYCLES) {
      const handoff = await this.send('brain_handoff', undefined, undefined, sessionKey)
      if (!this.isIntakeExecutionActive(executionId)) return
      const goal = isRecord(handoff) && typeof handoff.goal === 'string' ? handoff.goal.trim() : ''
      if (!goal) throw new Error('还没有可执行的任务目标，请先完成信息摄取。')
      const agentContext =
        isRecord(handoff) && typeof handoff.agent_context === 'string'
          ? handoff.agent_context.trim().slice(0, 20_000)
          : ''

      cycle += 1
      const message = [
        newSession
          ? '这是一个全新的赛博同事任务，不要沿用其他任务的目标或上下文。'
          : '继续当前赛博同事任务，保留已经完成的研究、计划、工具结果和验证证据。',
        !newSession && !answer && firstCycle
          ? '这是中断恢复：先核验已经生成的文件、外部任务和付费操作，再从未完成的步骤继续；不得重复产生副作用。'
          : '',
        continuation ? `上一轮尚未完成。共享大脑要求的下一步：${continuation}` : '',
        `当前任务目标：${goal}`,
        '用户的语音、屏幕材料和阶段一理解已保存在共享大脑中。',
        '优先使用共享大脑中已经提取的屏幕文字；不要用 Bash 反复检查截图格式。',
        agentContext ? `阶段一共享任务摘要：\n${agentContext}` : '',
        answer ? `用户刚刚回答了第二轮阻塞问题：${answer}` : '',
        '立即调用 mcp__cybercolleague__collaboration_tick，并按照它返回的唯一下一步开始执行。',
        '每完成一个工具动作都要把结果和验证证据写回共享大脑；失败时查明原因、修复并重试。',
        '不要重新询问已经提供的信息；深入调研发现的关键问题和权限问题必须向用户提出。',
        '如果共享大脑返回 ask_user 或 wait_for_user，只提出该问题并结束这一轮；绝不能代替用户回答或继续工具执行。',
        '完成后不要复述任务内容、执行过程或文档正文，最终只回复“任务已完成。”。'
      ]
        .filter(Boolean)
        .join('\n')

      this.updateIntakeExecution(executionId, { status: 'running', cycle })
      const reply = (
        await this.managedExecutor.execute(message, {
          newSession,
          timeoutMs: MANAGED_EXECUTION_TIMEOUT_MS
        })
      ).trim()
      firstCycle = false
      newSession = false
      answer = undefined
      if (!this.isIntakeExecutionActive(executionId)) return
      if (!reply) throw new Error('模型没有返回内容，请检查模型服务后重试。')
      const directive = await this.send('collaboration_tick', { user_message: '' }, undefined, sessionKey)
      if (!this.isIntakeExecutionActive(executionId)) return
      const pendingQuestion = questionFromDirective(directive)
      if (pendingQuestion) {
        await this.send('execution_reply_record', { reply: pendingQuestion.question }, undefined, sessionKey)
        this.updateIntakeExecution(executionId, {
          status: 'waiting_for_user',
          question: pendingQuestion.question,
          question_id: pendingQuestion.id,
          current_action: 'wait_for_user'
        })
        return
      }

      const action = directiveAction(directive)
      if (action === 'complete') {
        const visibleReply = compactExecutionReply(reply)
        await this.send('execution_reply_record', { reply: visibleReply }, undefined, sessionKey)
        this.updateIntakeExecution(executionId, {
          status: 'completed',
          reply: visibleReply,
          current_action: 'complete'
        })
        return
      }
      if (!action) throw new Error('共享大脑没有返回有效的下一步，任务已安全停止。')

      continuation = directiveSummary(directive)
      const directiveFingerprint = normalizeDirectiveFingerprint(continuation)
      stalledCycles = directiveFingerprint && directiveFingerprint === lastDirectiveFingerprint ? stalledCycles + 1 : 1
      lastDirectiveFingerprint = directiveFingerprint
      this.updateIntakeExecution(executionId, {
        status: 'running',
        cycle,
        current_action: action,
        last_directive_fingerprint: lastDirectiveFingerprint,
        stalled_cycles: stalledCycles
      })
      if (stalledCycles >= MANAGED_EXECUTION_MAX_STALLED_CYCLES) {
        throw new Error(
          `任务连续 ${MANAGED_EXECUTION_MAX_STALLED_CYCLES} 轮没有产生新的步骤或验证证据，已停止空转。请检查上方错误后重试。`
        )
      }
    }

    throw new Error(`任务连续执行已达到 ${MANAGED_EXECUTION_MAX_CYCLES} 轮，已停止以避免无效循环。`)
  }

  private intakeExecutionStatus(): IntakeExecutionState | { status: 'idle' } {
    return this.intakeExecution ? { ...this.intakeExecution } : { status: 'idle' }
  }

  private isIntakeExecutionActive(executionId: string): boolean {
    return Boolean(
      this.intakeExecution?.execution_id === executionId &&
        ['starting', 'running', 'waiting_for_user'].includes(this.intakeExecution.status)
    )
  }

  private cancelIntakeExecution(): IntakeExecutionState | { status: 'idle' } {
    this.managedExecutor.cancel?.()
    const current = this.intakeExecution
    if (!current || !['starting', 'running', 'waiting_for_user'].includes(current.status)) {
      return this.intakeExecutionStatus()
    }

    this.updateIntakeExecution(current.execution_id, { status: 'cancelled' })
    return { ...this.intakeExecution! }
  }

  private updateIntakeExecution(
    executionId: string,
    update: Pick<IntakeExecutionState, 'status'> &
      Partial<Pick<IntakeExecutionState, 'reply' | 'error' | 'question' | 'question_id' | 'cycle' | 'current_action'>> &
      Partial<Pick<IntakeExecutionState, 'last_directive_fingerprint' | 'stalled_cycles'>>
  ): void {
    if (!this.intakeExecution || this.intakeExecution.execution_id !== executionId) return
    if (this.intakeExecution.status === 'cancelled' && update.status !== 'cancelled') return
    this.intakeExecution = {
      ...this.intakeExecution,
      ...update,
      updated_at: new Date().toISOString()
    }
    this.persistIntakeExecution()
  }

  private async answerIntakeExecution(params: unknown, sessionKey?: string): Promise<unknown> {
    const answer = isRecord(params) && typeof params.answer === 'string' ? params.answer.trim() : ''
    if (!answer) throw new Error('没有识别到第二轮问题的回答。')
    const current = this.intakeExecution
    if (!current || current.status !== 'waiting_for_user') {
      throw new Error('当前没有等待回答的执行问题。')
    }

    const executionId = current.execution_id
    const contextualAnswer = contextualizeExecutionAnswer(current.question, answer)
    await this.send('collaboration_tick', { user_message: contextualAnswer }, undefined, sessionKey)
    if (!this.isIntakeExecutionActive(executionId)) return this.intakeExecutionStatus()
    this.updateIntakeExecution(executionId, {
      status: 'running',
      question: undefined,
      question_id: undefined
    })
    void this.runIntakeExecution(executionId, sessionKey, { newSession: false, answer: contextualAnswer }).catch(
      (error) => {
        const cause = toError(error)
        logger.error('CyberColleague intake execution resume failed', cause)
        this.updateIntakeExecution(executionId, { status: 'failed', error: cause.message })
      }
    )
    return { ...this.intakeExecution! }
  }

  private async restoreIntakeExecutionStatus(sessionKey?: string): Promise<unknown> {
    if (this.intakeExecution || this.intakeExecutionLoaded) return this.intakeExecutionStatus()
    this.intakeExecutionLoaded = true
    try {
      const raw = await readFile(this.intakeExecutionStatePath(), 'utf8')
      const restored = JSON.parse(raw) as unknown
      if (!isIntakeExecutionState(restored)) {
        logger.warn('Ignored an invalid persisted CyberColleague execution state')
        return { status: 'idle' }
      }
      this.intakeExecution = restored
      if (['starting', 'running'].includes(restored.status)) {
        this.managedExecutor.beginTask?.(restored.execution_id)
        this.updateIntakeExecution(restored.execution_id, { status: 'running' })
        void this.runIntakeExecution(restored.execution_id, restored.session_key || sessionKey, {
          newSession: false
        }).catch((error) => {
          const cause = toError(error)
          logger.error('CyberColleague persisted execution recovery failed', cause)
          this.updateIntakeExecution(restored.execution_id, { status: 'failed', error: cause.message })
        })
      }
      return this.intakeExecutionStatus()
    } catch (error) {
      if (isNodeError(error) && error.code !== 'ENOENT') {
        logger.warn('Failed to restore CyberColleague execution state', { error: error.message })
      }
      return { status: 'idle' }
    }
  }

  private intakeExecutionStatePath(): string {
    return path.join(resolveBridgeStateDir(), 'intake-execution.json')
  }

  private persistIntakeExecution(): void {
    if (!this.intakeExecution) return
    const snapshot = JSON.stringify(this.intakeExecution, null, 2)
    const statePath = this.intakeExecutionStatePath()
    this.intakeExecutionWrite = this.intakeExecutionWrite
      .catch(() => undefined)
      .then(async () => {
        await mkdir(path.dirname(statePath), { recursive: true, mode: 0o700 })
        const temporaryPath = `${statePath}.${process.pid}.tmp`
        await writeFile(temporaryPath, snapshot, { encoding: 'utf8', mode: 0o600 })
        await rename(temporaryPath, statePath)
      })
      .catch((error) => {
        logger.warn('Failed to persist CyberColleague execution state', {
          error: error instanceof Error ? error.message : String(error)
        })
      })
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
        ocr_text: ocrText,
        probe_foreground_window: true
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
    const active = this.doubao
    const capture = await this.sharedFrameSave(resolveBridgeStateDir(), params)
    const ocrText = await this.extractDesktopText(capture.path)
    const observation = await this.send(
      'ingest_desktop_capture',
      {
        path: capture.path,
        capture_dir: path.join(resolveBridgeStateDir(), 'conversation-captures'),
        width: capture.width,
        height: capture.height,
        ocr_text: ocrText,
        probe_foreground_window: true
      },
      undefined,
      sessionKey
    )
    if (active && this.doubao === active && sessionKey === CYBERCOLLEAGUE_DESKTOP_SESSION_KEY) {
      const items = isRecord(observation) && Array.isArray(observation.items) ? observation.items : []
      const item: unknown = items.at(-1)
      if (isRecord(item) && isRecord(item.metadata) && typeof item.metadata.capture_id === 'string') {
        active.latestCaptureId = item.metadata.capture_id
      }
      active.session.updateScreen(ocrText)
    }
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
    bridgeMethod: 'voice_capture_chunk' | 'intake_answer_chunk' | 'execution_answer_chunk' | 'conversation_voice_chunk'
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
    const active = this.doubao
    if (active) {
      this.doubao = undefined
      active.sender.removeListener('destroyed', active.onDestroyed)
      void active.session.stop().catch(() => undefined)
    }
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
    return method === 'study_materials' || method === 'intake_research'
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

export function contextualizeExecutionAnswer(question: string | undefined, answer: string): string {
  const normalizedQuestion = question?.replace(/\s+/g, ' ').trim()
  const normalizedAnswer = answer.trim()
  if (!normalizedQuestion) return normalizedAnswer
  return `用户针对第二轮阻塞问题“${normalizedQuestion}”回答：${normalizedAnswer}`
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

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && 'code' in error
}

function isIntakeExecutionState(value: unknown): value is IntakeExecutionState {
  if (!isRecord(value)) return false
  const statuses: IntakeExecutionState['status'][] = [
    'starting',
    'running',
    'waiting_for_user',
    'completed',
    'failed',
    'cancelled'
  ]
  if (
    typeof value.execution_id !== 'string' ||
    !statuses.includes(value.status as IntakeExecutionState['status']) ||
    typeof value.started_at !== 'string' ||
    typeof value.updated_at !== 'string'
  ) {
    return false
  }
  if (value.status === 'waiting_for_user' && typeof value.question !== 'string') return false
  if (
    typeof value.cycle !== 'undefined' &&
    (typeof value.cycle !== 'number' || !Number.isInteger(value.cycle) || value.cycle < 0)
  )
    return false
  if (typeof value.current_action !== 'undefined' && typeof value.current_action !== 'string') return false
  if (
    typeof value.stalled_cycles !== 'undefined' &&
    (typeof value.stalled_cycles !== 'number' || !Number.isInteger(value.stalled_cycles) || value.stalled_cycles < 0)
  )
    return false
  if (typeof value.last_directive_fingerprint !== 'undefined' && typeof value.last_directive_fingerprint !== 'string')
    return false
  return true
}

function directiveAction(value: unknown): string {
  return isRecord(value) && typeof value.action === 'string' ? value.action.trim() : ''
}

function directiveSummary(value: unknown): string {
  if (!isRecord(value)) return ''
  const action = typeof value.action === 'string' ? value.action.trim() : ''
  const target = typeof value.target === 'string' ? value.target.trim() : ''
  const reason = typeof value.reason === 'string' ? value.reason.trim() : ''
  return [action, target, reason].filter(Boolean).join('；').slice(0, 1_000)
}

function normalizeDirectiveFingerprint(summary: string): string {
  return summary.trim().replace(/\s+/g, ' ').toLocaleLowerCase().slice(0, 1_000)
}

function questionFromDirective(value: unknown): { id: string; question: string } | null {
  if (!isRecord(value)) return null
  const action = typeof value.action === 'string' ? value.action : ''
  const question = typeof value.question === 'string' ? value.question.trim() : ''
  if (!['ask_user', 'wait_for_user'].includes(action) || !question) return null
  return {
    id: typeof value.question_id === 'string' ? value.question_id : '',
    question
  }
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

async function readDotEnvMap(filePath: string): Promise<Record<string, string>> {
  try {
    const raw = await readFile(filePath, 'utf8')
    const result: Record<string, string> = {}
    for (const rawLine of raw.split(/\r?\n/)) {
      const line = rawLine.trim()
      if (!line || line.startsWith('#')) continue
      const eqIndex = line.indexOf('=')
      if (eqIndex <= 0) continue
      const key = line.slice(0, eqIndex).trim()
      if (!/^[A-Z0-9_]+$/i.test(key)) continue
      let value = line.slice(eqIndex + 1).trim()
      if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
        value = value.slice(1, -1)
      }
      result[key] = value
    }
    return result
  } catch {
    return {}
  }
}

function serializeDotEnvMap(values: Record<string, string>): string {
  const lines = Object.entries(values)
    .filter(([key, value]) => /^[A-Z0-9_]+$/i.test(key) && typeof value === 'string')
    .map(([key, value]) => `${key}=${value.replace(/[\r\n]+/g, ' ').trim()}`)
  return `${lines.join('\n')}\n`
}
