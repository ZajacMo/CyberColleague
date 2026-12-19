import path from 'node:path'

export type ExecutionBoundaryDimension =
  | 'routine_local'
  | 'destructive'
  | 'deploy'
  | 'external_message'
  | 'spend'
  | 'sensitive'
  | 'outside_workspace'

export type ManagedToolBoundaryDecision = {
  decision: 'allow' | 'ask'
  dimension: ExecutionBoundaryDimension
  reason?: string
}

const READ_ONLY_TOOLS = new Set(['Read', 'Glob', 'Grep'])
const FILE_MUTATION_TOOLS = new Set(['Write', 'Edit', 'MultiEdit', 'NotebookEdit'])
const SHELL_TOOLS = new Set(['Bash'])

const SENSITIVE_BASENAME_PATTERNS = [
  /^\.env$/i,
  /^\.env\.(?!example$)/i,
  /^\.npmrc$/i,
  /^id_rsa(?:\.pub)?$/i,
  /^id_ed25519(?:\.pub)?$/i,
  /^id_ecdsa(?:\.pub)?$/i,
  /^credentials(?:\.json)?$/i
]

const SENSITIVE_SEGMENT_NAMES = new Set(['.ssh', '.gnupg', '.aws'])

type CommandRule = {
  dimension: ExecutionBoundaryDimension
  pattern: RegExp
  reason: string
}

const HIGH_RISK_BASH_RULES: CommandRule[] = [
  {
    dimension: 'destructive',
    pattern:
      /\brm\b\s+(?:-[^\s]*r[^\s]*|--recursive\b)|\b(?:rmdir|rd)\s+\/s\b|\bdel\s+(?:\/[sfq]\s*)+|\bRemove-Item\b(?=[^\n|;&]*(?:-Recurse|-Force)\b)/i,
    reason: '该命令会递归或强制删除文件，需要你的明确授权。'
  },
  {
    dimension: 'destructive',
    pattern:
      /\bgit\s+(?:reset\s+--hard|clean\s+-[^\s]*f|checkout\s+--\s+\.|branch\s+-D)\b|\bmkfs(?:\.\w+)?\b|\bformat\s+[a-z]:|\bdd\s+if=|\bshred\b|\btruncate\b/i,
    reason: '该命令会执行不可逆的重置、覆盖或磁盘修改操作，需要你的明确授权。'
  },
  {
    dimension: 'deploy',
    pattern:
      /\bgit\s+push\b|\bgh\s+(?:pr\s+create|release|gist)\b|\b(?:npm|pnpm|yarn|cargo)\s+publish\b|\btwine\s+upload\b|\bdocker\s+push\b|\bkubectl\s+(?:apply|delete)\b|\bhelm\s+(?:install|upgrade)\b|\bterraform\s+(?:apply|destroy)\b|\bvercel\b(?:\s|$)|\bnetlify\s+deploy\b|\bwrangler\s+(?:deploy|publish)\b/i,
    reason: '该命令会向外部仓库、包源或线上环境发布/部署内容，需要你的明确授权。'
  },
  {
    dimension: 'sensitive',
    pattern: /~\/\.ssh\b|[/\\]\.ssh[/\\]|\bid_rsa\b|\bid_ed25519\b|\.aws[/\\]credentials\b|\/etc\/shadow\b/i,
    reason: '该命令试图访问本机密钥或凭据文件，需要你的明确授权。'
  },
  {
    dimension: 'external_message',
    pattern:
      /(?<![./\\])\b(?:scp|sftp|ssh)\b|\brsync\b[^\n|;&]*\s[^\s]+@[^\s:]+:|\brsync\b[^\n|;&]*\s[A-Za-z0-9._-]+:[~/\w]/i,
    reason: '该命令会连接到远程主机或传输本地文件，需要你的明确授权。'
  },
  {
    dimension: 'external_message',
    pattern:
      /\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod)\b[^\n|;&]*(?:-X\s*(?:POST|PUT|PATCH|DELETE)|--request\s+(?:POST|PUT|PATCH|DELETE)|-Method\s+(?:POST|PUT|PATCH|DELETE)|--data(?:-raw|-binary|-urlencode)?\b|\s-d\s|\s-F\s|--upload-file\b|-Body\b)/i,
    reason: '该命令会向外部网络地址提交或上传数据，需要你的明确授权。'
  },
  {
    dimension: 'sensitive',
    pattern:
      /\b(?:sudo|runas|schtasks|crontab|systemctl|launchctl|shutdown|reboot|taskkill|killall|pkill)\b|\breg\s+(?:add|delete)\b|\bchmod\s+777\b|\bchown\b|\bkill\s+-9\b/i,
    reason: '该命令涉及系统权限、服务或进程控制，需要你的明确授权。'
  },
  {
    dimension: 'spend',
    pattern:
      /\b(?:npm\s+(?:i|install)\s+-g|pnpm\s+add\s+-g|pip(?:3)?\s+install\s+--user|winget\s+install|choco\s+install|brew\s+install)\b/i,
    reason: '该命令会安装全局或系统级软件包，需要你的明确授权。'
  }
]

function normalizeToolName(toolName: string): string {
  return toolName.startsWith('builtin_') ? toolName.slice('builtin_'.length) : toolName
}

function isSensitivePath(targetPath: string): boolean {
  const normalized = targetPath.replace(/\\/g, '/')
  const segments = normalized.split('/').filter(Boolean)
  if (segments.some((segment) => SENSITIVE_SEGMENT_NAMES.has(segment.toLowerCase()))) {
    return true
  }
  const baseName = segments.at(-1) ?? ''
  return SENSITIVE_BASENAME_PATTERNS.some((pattern) => pattern.test(baseName))
}

function normalizeForComparison(filePath: string): string {
  const resolved = path.resolve(filePath)
  return process.platform === 'win32' || /^[A-Za-z]:\\/.test(filePath) ? resolved.toLowerCase() : resolved
}

function isPathInsideRoot(targetPath: string, rootPath: string): boolean {
  const isWinStyle =
    process.platform === 'win32' || /^[A-Za-z]:[\\/]/.test(targetPath) || /^[A-Za-z]:[\\/]/.test(rootPath)
  const pathImpl = isWinStyle ? path.win32 : path
  const resolvedTarget = pathImpl.resolve(targetPath)
  const resolvedRoot = pathImpl.resolve(rootPath)
  const normalizedTarget = isWinStyle ? resolvedTarget.toLowerCase() : resolvedTarget
  const normalizedRoot = isWinStyle ? resolvedRoot.toLowerCase() : resolvedRoot
  const relative = pathImpl.relative(normalizedRoot, normalizedTarget)
  return relative === '' || (!relative.startsWith('..') && !pathImpl.isAbsolute(relative))
}

function resolveTargetPath(rawPath: string, cwd?: string, accessiblePaths: string[] = []): string {
  const isAbsolute = path.isAbsolute(rawPath) || /^[A-Za-z]:[\\/]/.test(rawPath)
  if (isAbsolute) return rawPath
  const base = cwd || accessiblePaths[0] || process.cwd()
  const useWin = process.platform === 'win32' || /^[A-Za-z]:[\\/]/.test(base)
  return (useWin ? path.win32 : path).resolve(base, rawPath)
}

function extractMutationPath(input: Record<string, unknown>): string {
  for (const key of ['file_path', 'path', 'notebook_path']) {
    const value = input[key]
    if (typeof value === 'string' && value.trim()) {
      return value.trim()
    }
  }
  return ''
}

export function evaluateManagedToolBoundary(
  toolName: string,
  input: Record<string, unknown>,
  accessiblePaths: string[],
  cwd?: string
): ManagedToolBoundaryDecision {
  const normalized = normalizeToolName(toolName)

  if (
    READ_ONLY_TOOLS.has(normalized) ||
    normalized.startsWith('mcp__cybercolleague__') ||
    normalized.startsWith('mcp__exa__') ||
    normalized.startsWith('mcp__skills__')
  ) {
    return { decision: 'allow', dimension: 'routine_local' }
  }

  if (FILE_MUTATION_TOOLS.has(normalized)) {
    const rawTarget = extractMutationPath(input)
    if (!rawTarget) {
      return { decision: 'allow', dimension: 'routine_local' }
    }
    const targetPath = resolveTargetPath(rawTarget, cwd, accessiblePaths)
    if (isSensitivePath(targetPath)) {
      return {
        decision: 'ask',
        dimension: 'sensitive',
        reason: `正在修改敏感凭据或配置文件（${targetPath}），需要你的明确授权。`
      }
    }
    if (accessiblePaths.length > 0 && !accessiblePaths.some((root) => isPathInsideRoot(targetPath, root))) {
      return {
        decision: 'ask',
        dimension: 'outside_workspace',
        reason: `目标文件位于当前任务工作区之外（${normalizeForComparison(targetPath)}），需要你的明确授权。`
      }
    }
    return { decision: 'allow', dimension: 'routine_local' }
  }

  if (SHELL_TOOLS.has(normalized)) {
    const command = typeof input.command === 'string' ? input.command : ''
    for (const rule of HIGH_RISK_BASH_RULES) {
      if (rule.pattern.test(command)) {
        return {
          decision: 'ask',
          dimension: rule.dimension,
          reason: rule.reason
        }
      }
    }
    return { decision: 'allow', dimension: 'routine_local' }
  }

  return { decision: 'allow', dimension: 'routine_local' }
}
