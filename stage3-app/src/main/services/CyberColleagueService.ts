import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import path from 'node:path'

import { loggerService } from '@logger'

const logger = loggerService.withContext('CyberColleagueService')

type PendingRequest = {
  resolve: (value: unknown) => void
  reject: (error: Error) => void
  onChunk?: (chunk: string) => void
}

type BridgeMessage = {
  id?: number
  ok?: boolean
  result?: unknown
  error?: unknown
  chunk?: string
}

export function resolveBridgeCwd(): string {
  return process.env.CYBERCOLLEAGUE_DIR || path.resolve(process.cwd(), '..')
}

export function resolvePythonPath(cwd: string = resolveBridgeCwd()): string {
  return (
    process.env.CYBERCOLLEAGUE_PYTHON ||
    path.join(cwd, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  )
}

class CyberColleagueService {
  private process: ChildProcessWithoutNullStreams | null = null
  private nextId = 1
  private stdoutBuffer = ''
  private pending = new Map<number, PendingRequest>()

  start(): void {
    if (this.process) {
      return
    }

    const cwd = resolveBridgeCwd()
    const pythonPath = resolvePythonPath(cwd)

    try {
      this.process = spawn(pythonPath, ['-m', 'cybercolleague.bridge'], {
        cwd,
        env: {
          ...process.env,
          PYTHONUNBUFFERED: '1'
        }
      })
    } catch (error) {
      logger.error('Failed to spawn CyberColleague bridge', error as Error)
      throw toError(error)
    }

    this.process.stdout.on('data', (data: Buffer) => {
      this.handleStdout(data.toString('utf8'))
    })

    this.process.stderr.on('data', (data: Buffer) => {
      logger.warn(data.toString('utf8').trim())
    })

    this.process.on('error', (error) => {
      logger.error('CyberColleague bridge process error', error)
      this.process = null
      this.rejectAll(error)
    })

    this.process.on('exit', (code, signal) => {
      logger.warn(`CyberColleague bridge exited with code ${code ?? 'null'} and signal ${signal ?? 'null'}`)
      this.process = null
      this.stdoutBuffer = ''
      this.rejectAll(new Error(`CyberColleague bridge exited with code ${code ?? 'null'} and signal ${signal ?? 'null'}`))
    })
  }

  request(method: string, params?: unknown): Promise<unknown> {
    return this.send(method, params)
  }

  requestStream(method: string, params: unknown, onChunk: (chunk: string) => void): Promise<unknown> {
    return this.send(method, params, onChunk)
  }

  stop(): void {
    if (!this.process) {
      return
    }

    const bridgeProcess = this.process
    this.process = null
    this.stdoutBuffer = ''
    this.rejectAll(new Error('CyberColleague bridge stopped'))
    bridgeProcess.kill()
  }

  private send(method: string, params?: unknown, onChunk?: (chunk: string) => void): Promise<unknown> {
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
    const payload = JSON.stringify({ id, method, params }) + '\n'

    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, onChunk })

      bridgeProcess.stdin.write(payload, (error) => {
        if (!error) {
          return
        }

        this.pending.delete(id)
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
      try {
        pending.onChunk?.(message.chunk)
      } catch (error) {
        logger.warn('CyberColleague stream chunk handler failed', error as Error)
      }
      return
    }

    if (message.ok === true) {
      this.pending.delete(message.id)
      pending.resolve(message.result)
      return
    }

    if (message.ok === false) {
      this.pending.delete(message.id)
      pending.reject(toError(message.error))
      return
    }

    this.pending.delete(message.id)
    pending.reject(new Error(`Invalid CyberColleague bridge response for id: ${message.id}`))
  }

  private rejectAll(error: Error): void {
    for (const pending of this.pending.values()) {
      pending.reject(error)
    }
    this.pending.clear()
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

export const cyberColleagueService = new CyberColleagueService()
