import { randomUUID } from 'node:crypto'
import fs from 'node:fs/promises'
import path from 'node:path'

import type { Options } from '@anthropic-ai/claude-agent-sdk'
import { application } from '@application'
import { agentService } from '@data/services/AgentService'
import { agentSessionService } from '@data/services/AgentSessionService'
import { loggerService } from '@logger'
import { modelsService } from '@main/apiServer/services/models'
import type { AgentEntity, AgentSessionEntity } from '@shared/data/api/schemas/agents'
import type { GetAgentSessionResponse } from '@types'

const logger = loggerService.withContext('CyberColleagueManagedExecutor')
const MANAGED_AGENT_MARKER = 'cybercolleague_managed'
const MANAGED_AGENT_NAME = 'CyberColleague'
const MANAGED_SESSION_NAME = '主要任务'
// The managed colleague is intentionally the end-to-end execution surface.
// Bash is included here so non-consequential local work (inspecting captured
// files, running document-generation scripts and verifying outputs) does not
// deadlock on an approval prompt that is hidden outside the normal agent chat.
// The execution prompt still requires explicit confirmation for consequential
// actions, and the SDK-wide deny list remains in force.
const MANAGED_ALLOWED_TOOLS = ['Read', 'Glob', 'Grep', 'Edit', 'Write', 'Bash']
const MANAGED_INSTRUCTIONS = [
  'You are the shared colleague of CyberColleague, continuing one desktop video and voice task.',
  'The latest user instruction controls whether to ask, research, or act. Never treat an answer as permission to execute.',
  'At the beginning of each turn, call mcp__cybercolleague__collaboration_tick with the latest user message.',
  'If its action is ask_user or wait_for_user, ask that question and end the turn. Never answer your own question or invoke execution tools while waiting.',
  'A request to discuss, clarify, or wait must not modify files, even if an earlier plan is ready.',
  'Use the shared brain for screen material, spoken answers, research and execution evidence. Do not reset it between phases.',
  'The user never needs to configure agents or internal roles.',
  'Request user permission before consequential actions, verify material results, and report concise evidence.'
].join('\n')

type AgentStore = Pick<typeof agentService, 'createAgent' | 'listAgents'> &
  Partial<Pick<typeof agentService, 'updateAgent'>>
type SessionStore = Pick<typeof agentSessionService, 'createSession' | 'listSessions'>
type ModelCatalog = Pick<typeof modelsService, 'getModels'>
type MessageOrchestrator = {
  createSessionMessage: (
    session: GetAgentSessionResponse,
    input: { content: string },
    abortController: AbortController,
    options: { persist: boolean; displayContent: string }
  ) => Promise<{ stream: ReadableStream; completion: Promise<unknown> }>
}
type MessageOrchestratorResolver = MessageOrchestrator | (() => MessageOrchestrator | Promise<MessageOrchestrator>)

export type ExecutionModelOption = {
  id: string
  displayName: string
  provider: string
}

export type ExecutionModelInspection = {
  configured: boolean
  selectedModelId: string
  selectedDisplayName: string
  pinnedModelId: string | null
  driftError: string
  availableModels: ExecutionModelOption[]
}

export type ManagedExecutorDependencies = {
  agents: AgentStore
  sessions: SessionStore
  models: ModelCatalog
  messages: MessageOrchestratorResolver
  getPreferredModelId: () => string | null
  getPinnedModelId?: () => string | null | Promise<string | null>
  getWorkspaceRoot: () => string
}

export type ManagedExecutionOptions = {
  timeoutMs?: number
  effort?: Options['effort']
  thinking?: Options['thinking']
  newSession?: boolean
}

const defaultDependencies: ManagedExecutorDependencies = {
  agents: agentService,
  sessions: agentSessionService,
  models: modelsService,
  // Import lazily so bridge-only tests and startup paths do not initialize the
  // Claude Code runtime until CyberColleague actually executes a task.
  messages: async () =>
    (await import('@main/services/agents/services/SessionMessageOrchestrator')).sessionMessageOrchestrator,
  getPreferredModelId: () => application.get('PreferenceService').get('chat.default_model_id') ?? null,
  getPinnedModelId: () => readPinnedExecutionModelFromDisk(),
  getWorkspaceRoot: () => application.getPath('feature.agents.workspaces')
}

export class CyberColleagueManagedExecutor {
  private activeSession: AgentSessionEntity | null = null
  private activeSessionModelId: string | null = null
  private activeAbortController: AbortController | null = null
  private freshSessionPending = false
  private taskWorkspaceId: string = randomUUID()

  constructor(private readonly dependencies: ManagedExecutorDependencies = defaultDependencies) {}

  beginTask(taskId?: string): void {
    this.cancel()
    this.activeSession = null
    this.activeSessionModelId = null
    this.freshSessionPending = true
    this.taskWorkspaceId = safeTaskWorkspaceId(taskId)
  }

  cancel(): boolean {
    const active = this.activeAbortController
    if (!active) return false
    active.abort()
    this.activeAbortController = null
    return true
  }

  async execute(message: string, options: ManagedExecutionOptions = {}): Promise<string> {
    // Only one managed turn may own the colleague at a time. Starting a new
    // turn also releases a previous turn that is stuck on a tool or approval.
    this.activeAbortController?.abort()
    const abortController = new AbortController()
    this.activeAbortController = abortController
    const startFresh = Boolean(options.newSession || this.freshSessionPending)
    this.freshSessionPending = false
    const execution = this.run(message, abortController, { ...options, newSession: startFresh })

    let timer: NodeJS.Timeout | undefined
    try {
      if (!options.timeoutMs || options.timeoutMs <= 0) return await execution
      return await Promise.race([
        execution,
        new Promise<never>((_, reject) => {
          timer = setTimeout(() => {
            abortController.abort()
            reject(new Error(`赛博同事执行超时（${Math.ceil(options.timeoutMs! / 1000)} 秒），已自动停止。`))
          }, options.timeoutMs)
          timer.unref?.()
        })
      ])
    } finally {
      if (timer) clearTimeout(timer)
      if (this.activeAbortController === abortController) this.activeAbortController = null
    }
  }

  private async run(
    message: string,
    abortController: AbortController,
    options: ManagedExecutionOptions
  ): Promise<string> {
    const session = await this.ensureSession(Boolean(options.newSession))
    const messages = await (typeof this.dependencies.messages === 'function'
      ? this.dependencies.messages()
      : this.dependencies.messages)
    const input = {
      content: message,
      ...(options.effort ? { effort: options.effort } : {}),
      ...(options.thinking ? { thinking: options.thinking } : {})
    }
    const { stream, completion } = await messages.createSessionMessage(
      session as GetAgentSessionResponse,
      input,
      abortController,
      { persist: true, displayContent: message }
    )

    // Observe completion immediately. Some SDK failures reject completion
    // before the stream closes; without this race they become an unhandled
    // rejection while the UI remains stuck in its running state.
    const completionFailure = completion.then<never>(
      () => new Promise<never>(() => undefined),
      (error) => {
        throw error
      }
    )
    try {
      const reply = await Promise.race([collectAssistantText(stream), completionFailure])
      await completion
      return reply
    } catch (error) {
      abortController.abort()
      throw error
    }
  }

  private async ensureSession(forceNew: boolean): Promise<AgentSessionEntity> {
    const pinnedModelId = ((await this.dependencies.getPinnedModelId?.()) ?? '').trim() || null
    if (pinnedModelId) {
      const pinnedModel = await this.resolveModel()
      if (this.activeSession && this.activeSessionModelId && this.activeSessionModelId !== pinnedModel.id) {
        this.activeSession = null
      }
    }
    if (this.activeSession && !forceNew) return this.activeSession

    const { agents } = await this.dependencies.agents.listAgents({ limit: 500 })
    let managedAgent = agents.find(isManagedAgent)

    if (!managedAgent) {
      managedAgent = await this.createManagedAgent()
    } else {
      managedAgent = await this.normalizeManagedAgent(managedAgent)
    }

    if (!forceNew) {
      const { sessions } = await this.dependencies.sessions.listSessions(managedAgent.id, { limit: 1 })
      if (sessions[0]) {
        this.activeSession = sessions[0]
        this.activeSessionModelId = managedAgent.model ?? null
        return sessions[0]
      }
    }

    const session = await this.dependencies.sessions.createSession(managedAgent.id, {
      name: MANAGED_SESSION_NAME
    })
    if (!session) {
      throw new Error('CyberColleague 无法创建内部执行会话。')
    }
    this.activeSession = session
    this.activeSessionModelId = managedAgent.model ?? null
    return session
  }

  private async createManagedAgent(): Promise<AgentEntity> {
    const model = await this.resolveModel()
    const workspacePath = this.currentTaskWorkspacePath()
    await fs.mkdir(workspacePath, { recursive: true })

    logger.info('Creating the managed CyberColleague executor', { model: model.id, workspacePath })
    return await this.dependencies.agents.createAgent({
      type: 'claude-code',
      name: MANAGED_AGENT_NAME,
      description: 'CyberColleague 自动维护的后台执行同事，无需手动配置。',
      accessiblePaths: [workspacePath],
      instructions: MANAGED_INSTRUCTIONS,
      model: model.id,
      allowedTools: MANAGED_ALLOWED_TOOLS,
      configuration: {
        [MANAGED_AGENT_MARKER]: true,
        permission_mode: 'acceptEdits',
        max_turns: 100
      }
    })
  }

  private async normalizeManagedAgent(agent: AgentEntity): Promise<AgentEntity> {
    const configuration = (agent.configuration as Record<string, unknown> | undefined) ?? {}
    const allowedTools = Array.from(new Set([...(agent.allowedTools ?? []), ...MANAGED_ALLOWED_TOOLS]))
    const workspacePath = this.currentTaskWorkspacePath()
    const pinnedModelId = ((await this.dependencies.getPinnedModelId?.()) ?? '').trim() || null
    const preferredModelId = this.dependencies.getPreferredModelId()?.trim() || null
    let targetModelId: string | undefined
    if (pinnedModelId) {
      targetModelId = (await this.resolveModel()).id
    } else if (preferredModelId) {
      const response = await this.dependencies.models.getModels({ providerType: 'anthropic', offset: 0, limit: 500 })
      if (response?.data?.length) {
        const matched = findModelCandidate(response.data, preferredModelId)
        if (matched) targetModelId = matched.id
      }
    }

    const modelChanged = Boolean(targetModelId && agent.model !== targetModelId)
    const alreadyCurrent =
      !modelChanged &&
      configuration.permission_mode === 'acceptEdits' &&
      agent.instructions === MANAGED_INSTRUCTIONS &&
      agent.accessiblePaths?.length === 1 &&
      agent.accessiblePaths[0] === workspacePath &&
      MANAGED_ALLOWED_TOOLS.every((tool) => agent.allowedTools?.includes(tool))
    if (alreadyCurrent || !this.dependencies.agents.updateAgent) return agent

    await fs.mkdir(workspacePath, { recursive: true })
    if (modelChanged) {
      this.activeSession = null
    }
    const updated = await this.dependencies.agents.updateAgent(agent.id, {
      ...(targetModelId ? { model: targetModelId } : {}),
      instructions: MANAGED_INSTRUCTIONS,
      accessiblePaths: [workspacePath],
      allowedTools,
      configuration: {
        ...configuration,
        [MANAGED_AGENT_MARKER]: true,
        permission_mode: 'acceptEdits',
        max_turns: 100
      }
    })
    return updated ?? agent
  }

  private currentTaskWorkspacePath(): string {
    return path.join(this.dependencies.getWorkspaceRoot(), 'cybercolleague', 'tasks', this.taskWorkspaceId)
  }

  async inspectExecutionModels(): Promise<ExecutionModelInspection> {
    const response = await this.dependencies.models.getModels({ providerType: 'anthropic', offset: 0, limit: 500 })
    const list = response?.data ?? []
    const availableModels: ExecutionModelOption[] = list.map((model) => ({
      id: model.id,
      displayName: formatModelDisplayName(model),
      provider: model.provider ?? ''
    }))
    const pinnedModelId = ((await this.dependencies.getPinnedModelId?.()) ?? '').trim() || null

    if (list.length === 0) {
      return {
        configured: false,
        selectedModelId: pinnedModelId ?? '',
        selectedDisplayName: '',
        pinnedModelId,
        driftError: '',
        availableModels
      }
    }

    if (pinnedModelId) {
      const pinnedMatch = findModelCandidate(list, pinnedModelId)
      if (!pinnedMatch) {
        return {
          configured: false,
          selectedModelId: pinnedModelId,
          selectedDisplayName: pinnedModelId,
          pinnedModelId,
          driftError: buildPinnedModelDriftMessage(pinnedModelId),
          availableModels
        }
      }
      return {
        configured: true,
        selectedModelId: pinnedMatch.id,
        selectedDisplayName: formatModelDisplayName(pinnedMatch),
        pinnedModelId: pinnedMatch.id,
        driftError: '',
        availableModels
      }
    }

    const preferred = this.dependencies.getPreferredModelId()
    const selected = (preferred && findModelCandidate(list, preferred)) || list[0]
    return {
      configured: true,
      selectedModelId: selected.id,
      selectedDisplayName: formatModelDisplayName(selected),
      pinnedModelId: null,
      driftError: '',
      availableModels
    }
  }

  private async resolveModel() {
    const response = await this.dependencies.models.getModels({ providerType: 'anthropic', offset: 0, limit: 500 })
    const list = response?.data ?? []
    if (list.length === 0) {
      throw new Error('还没有可用于自动执行的模型。请先在“模型服务”中启用一个支持自动执行的模型。')
    }

    const pinnedModelId = ((await this.dependencies.getPinnedModelId?.()) ?? '').trim() || null
    if (pinnedModelId) {
      const pinnedMatch = findModelCandidate(list, pinnedModelId)
      if (!pinnedMatch) {
        throw new Error(buildPinnedModelDriftMessage(pinnedModelId))
      }
      return pinnedMatch
    }

    const preferred = this.dependencies.getPreferredModelId()
    if (preferred) {
      const preferredModel = findModelCandidate(list, preferred)
      if (preferredModel) return preferredModel
    }

    return list[0]
  }
}

type ModelCandidate = {
  id: string
  name?: string
  owned_by?: string
  provider?: string
  provider_model_id?: string
}

function findModelCandidate<T extends ModelCandidate>(list: T[], candidateId: string): T | undefined {
  const normalized = candidateId.trim()
  if (!normalized) return undefined
  const direct = list.find((model) => model.id === normalized)
  if (direct) return direct
  const separatorIndex = normalized.indexOf('::')
  if (separatorIndex > 0) {
    const providerId = normalized.slice(0, separatorIndex)
    const modelId = normalized.slice(separatorIndex + 2)
    return list.find((model) => model.provider === providerId && model.provider_model_id === modelId)
  }
  return undefined
}

function formatModelDisplayName(model: ModelCandidate): string {
  const owner = (model.owned_by || model.provider || '').trim()
  const modelName = (model.name || model.provider_model_id || model.id).trim()
  return owner && !modelName.toLowerCase().startsWith(owner.toLowerCase()) ? `${owner} · ${modelName}` : modelName
}

function buildPinnedModelDriftMessage(pinnedModelId: string): string {
  return `专用执行模型“${pinnedModelId}”当前不可用或已停用。为避免静默切换到其他模型，任务已暂停；请在工作台重新选择执行模型或在“模型服务”中恢复该模型。`
}

async function readPinnedExecutionModelFromDisk(): Promise<string | null> {
  try {
    const stateDir = process.env.CYBERCOLLEAGUE_STATE_DIR || application.getPath('feature.cybercolleague.state')
    if (!stateDir) return null
    const raw = await fs.readFile(path.join(stateDir, 'runtime-config.json'), 'utf8')
    const parsed = JSON.parse(raw) as Record<string, unknown>
    const modelId = typeof parsed?.executionModelId === 'string' ? parsed.executionModelId.trim() : ''
    return modelId || null
  } catch {
    return null
  }
}

function safeTaskWorkspaceId(taskId?: string): string {
  const normalized = taskId?.trim()
  return normalized && /^[a-zA-Z0-9_-]{1,128}$/.test(normalized) ? normalized : randomUUID()
}

function isManagedAgent(agent: AgentEntity): boolean {
  return (agent.configuration as Record<string, unknown> | undefined)?.[MANAGED_AGENT_MARKER] === true
}

async function collectAssistantText(stream: ReadableStream): Promise<string> {
  const reader = stream.getReader()
  let lastCompletedText = ''
  let currentBlockText = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    const part = value as {
      type?: string
      text?: string
      providerMetadata?: { raw?: { type?: string } }
    }
    if (part.providerMetadata?.raw?.type === 'user') continue

    if (part.type === 'text-delta' && part.text) {
      // The Claude Agent SDK adapter emits a snapshot of the current text
      // block on every update ("任" -> "任务" -> "任务已完成"), not a raw
      // token delta. Replacing the snapshot avoids concatenating every prefix
      // into the exponentially repeated completion text shown to the user.
      currentBlockText = part.text
    } else if (part.type === 'text-end' && currentBlockText) {
      // Claude Code emits short narration blocks before tool calls. The
      // workspace should expose only the last delivery block; internal
      // coordination remains available in the persisted agent transcript.
      lastCompletedText = currentBlockText
      currentBlockText = ''
    }
  }

  return (currentBlockText || lastCompletedText).replace(/\n+$/, '')
}
