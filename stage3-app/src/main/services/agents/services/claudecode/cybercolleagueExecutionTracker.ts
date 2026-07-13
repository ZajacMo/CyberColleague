type BridgeRequest = (method: string, params: Record<string, unknown>, sessionKey: string) => Promise<unknown>

const UNTRACKED_TOOLS = new Set([
  'Read',
  'Glob',
  'Grep',
  'AskUserQuestion',
  'TodoRead',
  'TodoWrite',
  'TaskOutput',
  'TaskStop'
])

export class CyberColleagueExecutionTracker {
  constructor(
    private readonly sessionKey: string,
    private readonly request: BridgeRequest
  ) {}

  async started(toolName: string, toolInput: unknown, toolUseId: string): Promise<boolean> {
    if (!shouldTrackTool(toolName)) return false
    await this.request(
      'automatic_execution_update',
      {
        kind: 'tool_started',
        summary: `Run ${displayToolName(toolName)}`,
        tool_name: toolName,
        details: compactValue(toolInput, 800),
        correlation_id: toolUseId
      },
      this.sessionKey
    )
    return true
  }

  async succeeded(toolName: string, toolResponse: unknown, toolUseId: string): Promise<boolean> {
    if (!shouldTrackTool(toolName)) return false
    await this.request(
      'automatic_execution_update',
      {
        kind: 'tool_succeeded',
        summary: `${displayToolName(toolName)} completed`,
        tool_name: toolName,
        details: compactValue(toolResponse, 1200),
        correlation_id: toolUseId
      },
      this.sessionKey
    )
    return true
  }

  async failed(toolName: string, error: string, toolUseId: string): Promise<boolean> {
    if (!shouldTrackTool(toolName)) return false
    await this.request(
      'automatic_execution_update',
      {
        kind: 'tool_failed',
        summary: `${displayToolName(toolName)} failed`,
        tool_name: toolName,
        details: error.slice(0, 1200),
        correlation_id: toolUseId
      },
      this.sessionKey
    )
    return true
  }
}

export function shouldTrackTool(toolName: string): boolean {
  const normalized = toolName.startsWith('builtin_') ? toolName.slice('builtin_'.length) : toolName
  if (UNTRACKED_TOOLS.has(normalized)) return false
  return !normalized.startsWith('mcp__cybercolleague__')
}

function displayToolName(toolName: string): string {
  return toolName.startsWith('builtin_') ? toolName.slice('builtin_'.length) : toolName
}

function compactValue(value: unknown, limit: number): string {
  try {
    const serialized = typeof value === 'string' ? value : JSON.stringify(value)
    return serialized.length > limit ? `${serialized.slice(0, limit)}...` : serialized
  } catch {
    return String(value).slice(0, limit)
  }
}
