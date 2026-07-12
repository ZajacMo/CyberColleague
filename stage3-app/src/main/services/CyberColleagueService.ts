import { type ChildProcessWithoutNullStreams, spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'

import { loggerService } from '@logger'
import { app } from 'electron'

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

  const candidates = [
    process.resourcesPath && path.join(process.resourcesPath, 'cybercolleague-runtime'),
    process.cwd(),
    path.resolve(process.cwd(), '..')
  ].filter((candidate): candidate is string => Boolean(candidate))
  return candidates.find(hasBridgeSource) || candidates[0]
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
  return (
    process.env.CYBERCOLLEAGUE_STATE_DIR || path.join(app.getPath('userData'), 'Data', 'CyberColleague', 'sessions')
  )
}

const DEFAULT_REQUEST_TIMEOUT_MS = 60_000
const LONG_REQUEST_TIMEOUT_MS = 300_000

export class CyberColleagueService {
  private process: ChildProcessWithoutNullStreams | null = null
  private nextId = 1
  private stdoutBuffer = ''
  private pending = new Map<number, PendingRequest>()

  constructor(private readonly requestTimeoutMs: number = resolveRequestTimeoutMs()) {}

  start(): void {
    if (this.process) {
      return
    }

    const cwd = resolveBridgeCwd()
    const pythonPath = resolvePythonPath(cwd)

    if (!hasBridgeSource(cwd)) {
      throw new Error(`CyberColleague Python source was not found under: ${cwd}`)
    }

    try {
      const bridgeProcess = spawn(pythonPath, ['-m', 'cybercolleague.bridge'], {
        cwd,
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
    return this.send(method, params, undefined, sessionKey)
  }

  requestStream(
    method: string,
    params: unknown,
    onChunk: (chunk: string) => void,
    sessionKey?: string
  ): Promise<unknown> {
    return this.send(method, params, onChunk, sessionKey)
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

function resolveRequestTimeoutMs(): number {
  const configured = Number(process.env.CYBERCOLLEAGUE_REQUEST_TIMEOUT_MS)
  return Number.isFinite(configured) && configured > 0 ? configured : DEFAULT_REQUEST_TIMEOUT_MS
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

export const cyberColleagueService = new CyberColleagueService()
