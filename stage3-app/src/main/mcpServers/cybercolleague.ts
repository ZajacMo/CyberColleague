import { loggerService } from '@logger'
import { cyberColleagueService } from '@main/services/CyberColleagueService'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import type { Tool } from '@modelcontextprotocol/sdk/types.js'
import { CallToolRequestSchema, ErrorCode, ListToolsRequestSchema, McpError } from '@modelcontextprotocol/sdk/types.js'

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

const TOOLS: Tool[] = [START_TASK_TOOL, INGEST_INFO_TOOL, GET_CHECKLIST_TOOL, ASK_MISSING_TOOL, STUDY_MATERIAL_TOOL]

type JsonRecord = Record<string, unknown>

class CyberColleagueServer {
  public mcpServer: McpServer

  constructor() {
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
      case 'start_task':
        return await cyberColleagueService.request('start_task', { goal: requiredString(args, 'goal') })
      case 'ingest_info':
        return await cyberColleagueService.request('ingest', { text: requiredString(args, 'text') })
      case 'get_checklist':
        return await cyberColleagueService.request('get_checklist', {})
      case 'ask_missing':
        return await cyberColleagueService.request('ask_missing', {})
      case 'study_material':
        return await cyberColleagueService.request('study_materials', {})
      default:
        throw new McpError(ErrorCode.MethodNotFound, `Unknown tool: ${toolName}`)
    }
  }
}

function requiredString(args: JsonRecord, key: string): string {
  const value = args[key]
  if (typeof value !== 'string' || !value.trim()) {
    throw new McpError(ErrorCode.InvalidParams, `'${key}' is required`)
  }
  return value
}

function formatResult(result: unknown): string {
  const parts: string[] = []
  const record = isRecord(result) ? result : undefined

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
    const questions = Array.isArray(result.questions) && result.questions.length > 0
      ? `\n   Questions: ${result.questions.map((question) => String(question)).join('; ')}`
      : ''
    return `${index + 1}. ${title}${readOk === undefined ? '' : ` (${readOk ? 'read_ok' : 'read_failed'})`}${summary}${questions}`
  })

  return `Study results:\n${lines.join('\n')}`
}

function isRecord(value: unknown): value is JsonRecord {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function numberValue(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

export default CyberColleagueServer
