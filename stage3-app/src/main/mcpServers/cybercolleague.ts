import { application } from '@application'
import { loggerService } from '@logger'
import { resolveBridgeCwd, resolveBridgeStateDir, resolvePythonPath } from '@main/services/CyberColleagueService'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import type { Tool } from '@modelcontextprotocol/sdk/types.js'
import { CallToolRequestSchema, ErrorCode, ListToolsRequestSchema, McpError } from '@modelcontextprotocol/sdk/types.js'

import { recallWorkspaceLongTermMemory } from './cybercolleagueLongTermMemory'
import { checkCyberColleagueReadiness } from './cybercolleagueReadiness'
import { capturePrimaryDesktop } from './cybercolleagueScreenCapture'
import { authorizeContextLocation, getPrimaryAgentWorkspace } from './cybercolleagueWorkspace'

const logger = loggerService.withContext('MCPServer:CyberColleague')

const START_TASK_TOOL: Tool = {
  name: 'start_task',
  description: '为一个目标建立信息清单（开始一个任务的信息收集）',
  inputSchema: {
    type: 'object',
    properties: {
      goal: {
        type: 'string',
        description: 'Task goal to build an information checklist for'
      }
    },
    required: ['goal']
  }
}

const HEALTH_CHECK_TOOL: Tool = {
  name: 'health_check',
  description: '检查 CyberColleague Python bridge 是否可用，并返回 cwd/python 诊断信息',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const READINESS_CHECK_TOOL: Tool = {
  name: 'readiness_check',
  description: '检查 bridge、持久化、工作区和屏幕权限，判断是否可以直接开始完整协作任务',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const COLLABORATION_TICK_TOOL: Tool = {
  name: 'collaboration_tick',
  description: '读取共享任务状态并返回当前唯一下一步；每轮开始和每次工具结果后调用',
  inputSchema: {
    type: 'object',
    properties: {
      user_message: {
        type: 'string',
        description: '本轮用户的新消息；若上一轮有待回答问题，会自动作为回答写回'
      },
      action_dimension: {
        type: 'string',
        enum: ['routine_local', 'external_message', 'deploy', 'spend', 'destructive'],
        description: '即将进行的操作类型，默认 routine_local'
      }
    }
  }
}

const BRAIN_START_TOOL: Tool = {
  name: 'brain_start',
  description: '初始化同一个三阶段共享任务大脑，并建立第一阶段信息清单',
  inputSchema: {
    type: 'object',
    properties: {
      goal: {
        type: 'string',
        description: 'Task goal for the shared brain'
      }
    },
    required: ['goal']
  }
}

const INGEST_INFO_TOOL: Tool = {
  name: 'ingest_info',
  description: '把用户讲的一段信息/材料填进清单空槽',
  inputSchema: {
    type: 'object',
    properties: {
      text: {
        type: 'string',
        description: 'Information or material to ingest into the current checklist'
      }
    },
    required: ['text']
  }
}

const ANSWER_CHECKLIST_TOOL: Tool = {
  name: 'answer_checklist',
  description: '把已经明确的信息写入指定清单项；适合从用户目标或材料中整理出确定事实后使用',
  inputSchema: {
    type: 'object',
    properties: {
      slot_key: {
        type: 'string',
        description: 'Checklist slot key returned by get_checklist'
      },
      text: {
        type: 'string',
        description: 'Specific, confirmed information for this checklist slot'
      }
    },
    required: ['slot_key', 'text']
  }
}

const OBSERVE_CONTEXT_TOOL: Tool = {
  name: 'observe_context',
  description: '把用户当前展示、打开或附加的工作材料连同来源信息写入共享大脑，供后续精读和执行引用',
  inputSchema: {
    type: 'object',
    properties: {
      content: {
        type: 'string',
        description: '当前可见内容、用户说明或材料的简短描述'
      },
      title: {
        type: 'string',
        description: '窗口、文件或网页标题'
      },
      uri_or_path: {
        type: 'string',
        description: '本地文件路径或网页 URL；没有时可省略'
      },
      source: {
        type: 'string',
        enum: [
          'screen',
          'file',
          'pdf',
          'document',
          'image',
          'spreadsheet',
          'presentation',
          'webpage',
          'code',
          'terminal',
          'dataset',
          'unknown'
        ],
        description: '材料来源；省略时根据路径和 MIME 类型推断'
      },
      mime_type: {
        type: 'string',
        description: '可选 MIME 类型，例如 application/pdf'
      },
      role: {
        type: 'string',
        enum: [
          'background',
          'goal',
          'constraint',
          'important_note',
          'reference',
          'current_state',
          'problem',
          'decision'
        ],
        description: '该材料在任务中的作用，默认 reference'
      },
      importance: {
        type: 'string',
        enum: ['low', 'medium', 'high', 'critical'],
        description: '重要程度，默认 medium'
      },
      pinned: {
        type: 'boolean',
        description: '是否固定保留在任务上下文中'
      }
    }
  }
}

const CAPTURE_SCREEN_TOOL: Tool = {
  name: 'capture_screen',
  description: '截取当前主屏幕并将可读取的图片路径和来源写入共享大脑；用户要求查看屏幕时使用',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const EXECUTION_UPDATE_TOOL: Tool = {
  name: 'execution_update',
  description: '结构化记录工具执行、失败、验证和最终交付；交付前必须先记录成功验证',
  inputSchema: {
    type: 'object',
    properties: {
      kind: {
        type: 'string',
        enum: [
          'tool_started',
          'tool_succeeded',
          'tool_failed',
          'verification_passed',
          'verification_failed',
          'delivered'
        ],
        description: '执行生命周期事件类型'
      },
      summary: {
        type: 'string',
        description: '简洁说明正在做什么、结果或交付内容'
      },
      tool_name: {
        type: 'string',
        description: '工具事件对应的工具名'
      },
      details: {
        type: 'string',
        description: '输入、输出、错误或交付位置的简短详情'
      },
      evidence: {
        type: 'string',
        description: '验证证据，例如测试命令和结果'
      },
      correlation_id: {
        type: 'string',
        description: '关联同一次工具调用的可选 ID'
      },
      completed_step: {
        type: 'string',
        description: '验证事件确认完成的计划步骤标题'
      }
    },
    required: ['kind', 'summary']
  }
}

const PLAN_UPDATE_TOOL: Tool = {
  name: 'plan_update',
  description: '把当前任务的具体有序步骤写入共享大脑；执行前使用，后续工具结果会完成对应步骤',
  inputSchema: {
    type: 'object',
    properties: {
      steps: {
        type: 'array',
        items: { type: 'string' },
        minItems: 1,
        maxItems: 20,
        description: '按执行顺序排列的具体任务步骤'
      }
    },
    required: ['steps']
  }
}

const REVIEW_UPDATE_TOOL: Tool = {
  name: 'review_update',
  description: '把用户对验证或交付结果的反馈写回共享大脑，并决定继续修改、等待或复审',
  inputSchema: {
    type: 'object',
    properties: {
      summary: {
        type: 'string',
        description: '用户反馈的准确摘要'
      },
      decision: {
        type: 'string',
        enum: ['approved', 'changes_requested', 'blocked', 'rejected'],
        description: '用户对当前结果的决定'
      },
      next_step: {
        type: 'string',
        description: '要求修改或阻塞时的具体下一步'
      }
    },
    required: ['summary', 'decision']
  }
}

const GET_CHECKLIST_TOOL: Tool = {
  name: 'get_checklist',
  description: '查看当前已知/缺失的信息清单',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const ASK_MISSING_TOOL: Tool = {
  name: 'ask_missing',
  description: '列出仍缺、需要向用户确认的关键信息',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const STUDY_MATERIAL_TOOL: Tool = {
  name: 'study_material',
  description: '自主精读已收集的材料，产出深度理解与进阶问题',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const BRAIN_HANDOFF_TOOL: Tool = {
  name: 'brain_handoff',
  description: '读取同一个共享任务大脑的 handoff，供 Cherry/Hermes 执行器继续工作',
  inputSchema: {
    type: 'object',
    properties: {}
  }
}

const BRAIN_PHASE_TOOL: Tool = {
  name: 'brain_phase',
  description: '切换共享任务大脑的阶段：quick_intake、deep_research、execution',
  inputSchema: {
    type: 'object',
    properties: {
      phase: {
        type: 'string',
        enum: ['quick_intake', 'deep_research', 'execution'],
        description: 'Brain phase to switch to'
      }
    },
    required: ['phase']
  }
}

const BRAIN_MEMORY_TOOL: Tool = {
  name: 'brain_memory',
  description: '把阶段信息写入共享任务大脑，而不是生成一次性最终 prompt',
  inputSchema: {
    type: 'object',
    properties: {
      text: {
        type: 'string',
        description: 'Memory content to store in the shared brain'
      },
      layer: {
        type: 'string',
        enum: ['working', 'context', 'research', 'execution', 'long_term'],
        description: 'Shared brain memory layer'
      },
      phase: {
        type: 'string',
        enum: ['quick_intake', 'deep_research', 'execution'],
        description: 'Optional phase for this memory; defaults to current phase'
      },
      title: {
        type: 'string',
        description: 'Optional memory title'
      },
      role: {
        type: 'string',
        description: 'Optional context role'
      },
      source: {
        type: 'string',
        description: 'Optional memory source'
      },
      importance: {
        type: 'string',
        description: 'Optional importance level'
      },
      pinned: {
        type: 'boolean',
        description: 'Whether this memory should stay pinned in task context'
      }
    },
    required: ['text', 'layer']
  }
}

const BRAIN_RECALL_LONG_TERM_TOOL: Tool = {
  name: 'brain_recall_long_term',
  description:
    '从当前 Cherry/Hermes agent workspace 的长期记忆中召回事实/日志，并写入 CyberColleague 共享大脑 long_term 层',
  inputSchema: {
    type: 'object',
    properties: {
      query: {
        type: 'string',
        description: 'Optional journal search query. FACT.md is always included when present.'
      },
      tag: {
        type: 'string',
        description: 'Optional journal tag filter'
      },
      limit: {
        type: 'integer',
        description: 'Max journal entries to recall, default 5'
      }
    }
  }
}

const TOOLS: Tool[] = [
  HEALTH_CHECK_TOOL,
  READINESS_CHECK_TOOL,
  COLLABORATION_TICK_TOOL,
  START_TASK_TOOL,
  BRAIN_START_TOOL,
  INGEST_INFO_TOOL,
  ANSWER_CHECKLIST_TOOL,
  OBSERVE_CONTEXT_TOOL,
  CAPTURE_SCREEN_TOOL,
  PLAN_UPDATE_TOOL,
  EXECUTION_UPDATE_TOOL,
  REVIEW_UPDATE_TOOL,
  GET_CHECKLIST_TOOL,
  ASK_MISSING_TOOL,
  STUDY_MATERIAL_TOOL,
  BRAIN_HANDOFF_TOOL,
  BRAIN_PHASE_TOOL,
  BRAIN_MEMORY_TOOL,
  BRAIN_RECALL_LONG_TERM_TOOL
]

type JsonRecord = Record<string, unknown>

class CyberColleagueServer {
  public mcpServer: McpServer
  private agentId?: string
  private sessionKey?: string

  constructor(agentId?: string, sessionId?: string, sessionKeyOverride?: string) {
    this.agentId = agentId
    this.sessionKey = sessionKeyOverride || (sessionId ? `${agentId || 'agent'}:${sessionId}` : agentId)
    this.mcpServer = new McpServer(
      {
        name: 'cybercolleague',
        version: '1.0.0'
      },
      {
        capabilities: {
          tools: {}
        }
      }
    )
    this.setupHandlers()
  }

  private setupHandlers() {
    this.mcpServer.server.setRequestHandler(ListToolsRequestSchema, async () => ({
      tools: TOOLS
    }))

    this.mcpServer.server.setRequestHandler(CallToolRequestSchema, async (request) => {
      const toolName = request.params.name
      const args = (request.params.arguments ?? {}) as JsonRecord

      try {
        const result = await this.callBridge(toolName, args)
        return {
          content: [{ type: 'text' as const, text: formatResult(result) }]
        }
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error)
        logger.error(`Tool error: ${toolName}`, { error: message })
        return {
          content: [{ type: 'text' as const, text: `Error: ${message}` }],
          isError: true
        }
      }
    })
  }

  private async callBridge(toolName: string, args: JsonRecord): Promise<unknown> {
    switch (toolName) {
      case 'health_check':
        return await this.healthCheck()
      case 'readiness_check':
        return await this.readinessCheck()
      case 'collaboration_tick': {
        const directive = await this.requestBridge('collaboration_tick', {
          user_message: optionalString(args, 'user_message'),
          action_dimension: optionalString(args, 'action_dimension')
        })
        if (!isRecord(directive) || directive.action !== 'observe_context') return directive
        const observation = await this.captureAndObserveDesktop()
        const next = await this.requestBridge('collaboration_tick', {
          user_message: '',
          action_dimension: optionalString(args, 'action_dimension')
        })
        return isRecord(next) ? { ...next, observation } : { next, observation }
      }
      case 'start_task':
        return await this.requestBridge('start_task', { goal: requiredString(args, 'goal') })
      case 'brain_start':
        return await this.requestBridge('brain_start', { goal: requiredString(args, 'goal') })
      case 'ingest_info':
        return await this.requestBridge('ingest', { text: requiredString(args, 'text') })
      case 'answer_checklist':
        return await this.requestBridge('answer_checklist', {
          slot_key: requiredString(args, 'slot_key'),
          text: requiredString(args, 'text')
        })
      case 'observe_context':
        assertContextProvided(args)
        {
          const uriOrPath = optionalString(args, 'uri_or_path')
          const authorizedLocation = uriOrPath ? await authorizeContextLocation(this.agentId, uriOrPath) : ''
          return await this.requestBridge('observe_context', {
            content: optionalString(args, 'content'),
            title: optionalString(args, 'title'),
            uri_or_path: authorizedLocation,
            source: optionalString(args, 'source'),
            mime_type: optionalString(args, 'mime_type'),
            role: optionalString(args, 'role'),
            importance: optionalString(args, 'importance'),
            pinned: optionalBoolean(args, 'pinned', false)
          })
        }
      case 'capture_screen': {
        return await this.captureAndObserveDesktop()
      }
      case 'plan_update':
        return await this.requestBridge('plan_update', {
          steps: requiredStringArray(args, 'steps')
        })
      case 'execution_update':
        return await this.requestBridge('execution_update', {
          kind: requiredString(args, 'kind'),
          summary: requiredString(args, 'summary'),
          tool_name: optionalString(args, 'tool_name'),
          details: optionalString(args, 'details'),
          evidence: optionalString(args, 'evidence'),
          correlation_id: optionalString(args, 'correlation_id'),
          completed_step: optionalString(args, 'completed_step')
        })
      case 'review_update':
        return await this.requestBridge('review_update', {
          summary: requiredString(args, 'summary'),
          decision: requiredString(args, 'decision'),
          next_step: optionalString(args, 'next_step')
        })
      case 'get_checklist':
        return await this.requestBridge('get_checklist', {})
      case 'ask_missing':
        return await this.requestBridge('ask_missing', {})
      case 'study_material':
        return await this.requestBridge('study_materials', {})
      case 'brain_handoff':
        return await this.requestBridge('brain_handoff', {})
      case 'brain_phase':
        return await this.requestBridge('brain_phase', { phase: requiredString(args, 'phase') })
      case 'brain_memory':
        return await this.requestBridge('brain_memory', {
          text: requiredString(args, 'text'),
          layer: requiredString(args, 'layer'),
          phase: optionalString(args, 'phase'),
          title: optionalString(args, 'title'),
          role: optionalString(args, 'role'),
          source: optionalString(args, 'source'),
          importance: optionalString(args, 'importance'),
          pinned: optionalBoolean(args, 'pinned', true)
        })
      case 'brain_recall_long_term':
        return await this.recallLongTermMemory(args)
      default:
        throw new McpError(ErrorCode.MethodNotFound, `Unknown tool: ${toolName}`)
    }
  }

  private async healthCheck(): Promise<unknown> {
    const cwd = resolveBridgeCwd()
    const python_path = resolvePythonPath(cwd)
    try {
      const ping = await this.requestBridge('ping', {})
      return {
        ok: true,
        cwd,
        python_path,
        state_dir: resolveBridgeStateDir(),
        screen_capture_backend: 'electron_desktopCapturer',
        ping
      }
    } catch (error) {
      return {
        ok: false,
        cwd,
        python_path,
        state_dir: resolveBridgeStateDir(),
        screen_capture_backend: 'electron_desktopCapturer',
        error: error instanceof Error ? error.message : String(error)
      }
    }
  }

  private async readinessCheck(): Promise<unknown> {
    const cwd = resolveBridgeCwd()
    const pythonPath = resolvePythonPath(cwd)
    const stateDir = resolveBridgeStateDir()
    const [ping, workspace] = await Promise.all([
      this.requestBridge('ping', {}),
      getPrimaryAgentWorkspace(this.agentId)
    ])
    return await checkCyberColleagueReadiness({ cwd, pythonPath, stateDir, workspace, ping })
  }

  private async captureAndObserveDesktop(): Promise<Record<string, unknown>> {
    const workspace = await getPrimaryAgentWorkspace(this.agentId)
    const capture = await capturePrimaryDesktop(workspace)
    const observed = await this.requestBridge('observe_context', {
      content: `CyberColleague captured the primary desktop (${capture.width}x${capture.height}).`,
      title: 'Current desktop',
      uri_or_path: capture.path,
      source: 'screen',
      mime_type: 'image/png',
      role: 'current_state',
      importance: 'high',
      pinned: false
    })
    return {
      captured: true,
      capture,
      items: isRecord(observed) && observed.item ? [observed.item] : []
    }
  }

  private async recallLongTermMemory(args: JsonRecord): Promise<unknown> {
    const recall = await recallWorkspaceLongTermMemory(this.agentId, {
      query: optionalString(args, 'query'),
      tag: optionalString(args, 'tag'),
      limit: numberArg(args, 'limit', 5)
    })

    if (!recall.text) {
      return recall
    }

    const brainMemory = await this.requestBridge('brain_memory', {
      text: recall.text,
      layer: 'long_term',
      phase: 'deep_research',
      title:
        recall.hermes_memory_found || recall.hermes_user_found
          ? 'Hermes long-term memory recall'
          : 'Workspace long-term memory recall',
      role: 'background',
      source: recall.hermes_memory_found || recall.hermes_user_found ? 'hermes-memory' : 'workspace-memory',
      importance: 'high',
      pinned: true
    })

    return {
      ...recall,
      brain_memory: brainMemory,
      text: recall.text
    }
  }

  private requestBridge(method: string, params: JsonRecord): Promise<unknown> {
    const service = application.get('CyberColleagueService')
    return this.sessionKey ? service.request(method, params, this.sessionKey) : service.request(method, params)
  }
}

function requiredString(args: JsonRecord, key: string): string {
  const value = args[key]
  if (typeof value !== 'string' || !value.trim()) {
    throw new McpError(ErrorCode.InvalidParams, `'${key}' is required`)
  }
  return value
}

function requiredStringArray(args: JsonRecord, key: string): string[] {
  const value = args[key]
  if (!Array.isArray(value)) {
    throw new McpError(ErrorCode.InvalidParams, `'${key}' must be an array`)
  }
  const items = value.map((item) => String(item).trim()).filter(Boolean)
  if (!items.length) {
    throw new McpError(ErrorCode.InvalidParams, `'${key}' must contain at least one step`)
  }
  return items
}

function assertContextProvided(args: JsonRecord): void {
  const hasContext = ['content', 'title', 'uri_or_path'].some((key) => optionalString(args, key).trim())
  if (!hasContext) {
    throw new McpError(ErrorCode.InvalidParams, "one of 'content', 'title', or 'uri_or_path' is required")
  }
}

function optionalString(args: JsonRecord, key: string): string {
  const value = args[key]
  return typeof value === 'string' ? value : ''
}

function optionalBoolean(args: JsonRecord, key: string, fallback: boolean): boolean {
  const value = args[key]
  return typeof value === 'boolean' ? value : fallback
}

function numberArg(args: JsonRecord, key: string, fallback: number): number {
  const value = args[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback
}

function formatResult(result: unknown): string {
  const parts: string[] = []
  const record = isRecord(result) ? result : undefined

  if (typeof record?.recalled === 'boolean') {
    parts.push(`Long-term recall: ${record.recalled ? 'matched' : 'none'}`)
  }

  if (typeof record?.current_phase === 'string') {
    parts.push(`Brain phase: ${record.current_phase}`)
  }

  if (typeof record?.task_status === 'string') {
    parts.push(`Task status: ${record.task_status}`)
  }

  if (record?.memory_by_layer && isRecord(record.memory_by_layer)) {
    parts.push(formatBrainMemory(record.memory_by_layer))
  }

  if (record?.progress && isRecord(record.progress)) {
    const filled = numberValue(record.progress.filled)
    const total = numberValue(record.progress.total)
    parts.push(`Checklist progress: known ${filled} / missing ${Math.max(total - filled, 0)} / total ${total}`)
  }

  if (record?.checklist && isRecord(record.checklist)) {
    parts.push(formatChecklist(record.checklist))
  }

  if (Array.isArray(record?.questions)) {
    parts.push(formatList('Missing questions', record.questions))
  }

  if (Array.isArray(record?.results)) {
    parts.push(formatStudyResults(record.results))
  }

  parts.push(`Raw JSON:\n${JSON.stringify(result, null, 2)}`)
  return parts.filter(Boolean).join('\n\n')
}

function formatChecklist(checklist: JsonRecord): string {
  const goal = typeof checklist.goal === 'string' && checklist.goal ? `Goal: ${checklist.goal}\n` : ''
  const slots = Array.isArray(checklist.slots) ? checklist.slots : []
  const lines = slots.map((slot) => {
    if (!isRecord(slot)) return `- ${String(slot)}`
    const key = typeof slot.key === 'string' ? slot.key : 'unknown'
    const description = typeof slot.description === 'string' ? slot.description : ''
    const status = typeof slot.status === 'string' ? slot.status : 'unknown'
    const value = typeof slot.value === 'string' && slot.value ? `: ${slot.value}` : ''
    return `- [${status}] ${key}${description ? ` - ${description}` : ''}${value}`
  })

  if (lines.length === 0) {
    return `${goal}Checklist slots: none`
  }

  return `${goal}Checklist slots:\n${lines.join('\n')}`
}

function formatList(title: string, values: unknown[]): string {
  if (values.length === 0) {
    return `${title}: none`
  }
  return `${title}:\n${values.map((value) => `- ${String(value)}`).join('\n')}`
}

function formatStudyResults(results: unknown[]): string {
  if (results.length === 0) {
    return 'Study results: none'
  }

  const lines = results.map((result, index) => {
    if (!isRecord(result)) return `${index + 1}. ${String(result)}`
    const title = typeof result.title === 'string' && result.title ? result.title : `Material ${index + 1}`
    const readOk = typeof result.read_ok === 'boolean' ? result.read_ok : undefined
    const summary = typeof result.summary === 'string' && result.summary ? `\n   Summary: ${result.summary}` : ''
    const questions =
      Array.isArray(result.questions) && result.questions.length > 0
        ? `\n   Questions: ${result.questions.map((question) => String(question)).join('; ')}`
        : ''
    return `${index + 1}. ${title}${readOk === undefined ? '' : ` (${readOk ? 'read_ok' : 'read_failed'})`}${summary}${questions}`
  })

  return `Study results:\n${lines.join('\n')}`
}

function formatBrainMemory(memoryByLayer: JsonRecord): string {
  const lines: string[] = []
  for (const [layer, value] of Object.entries(memoryByLayer)) {
    if (!Array.isArray(value) || value.length === 0) continue
    lines.push(`- ${layer}: ${value.length}`)
  }
  return lines.length > 0 ? `Shared brain memory:\n${lines.join('\n')}` : 'Shared brain memory: none'
}

function isRecord(value: unknown): value is JsonRecord {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function numberValue(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

export default CyberColleagueServer
