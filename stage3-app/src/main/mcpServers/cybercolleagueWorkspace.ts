import { realpath } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { agentService } from '@data/services/AgentService'

export async function getAgentWorkspacePaths(agentId: string | undefined): Promise<string[]> {
  if (!agentId) {
    throw new Error('CyberColleague workspace access requires an agent id')
  }

  const agent = await agentService.getAgent(agentId)
  if (!agent) throw new Error(`Agent not found: ${agentId}`)

  const workspaces = agent.accessiblePaths?.filter((item): item is string => Boolean(item?.trim())) ?? []
  if (!workspaces.length) throw new Error('Agent has no workspace path configured')
  return workspaces
}

export async function getPrimaryAgentWorkspace(agentId: string | undefined): Promise<string> {
  const [workspace] = await getAgentWorkspacePaths(agentId)
  return await canonicalPath(workspace)
}

export async function authorizeContextLocation(agentId: string | undefined, location: string): Promise<string> {
  const value = location.trim()
  if (!value) return ''

  const webUrl = parseWebUrl(value)
  if (webUrl) return webUrl

  const localPath = value.startsWith('file:') ? fileURLToPath(value) : expandHome(value)
  const configuredWorkspaces = await getAgentWorkspacePaths(agentId)
  const targetInput = path.isAbsolute(localPath) ? localPath : path.join(configuredWorkspaces[0], localPath)
  const [target, workspaces] = await Promise.all([
    canonicalPath(targetInput),
    Promise.all(configuredWorkspaces.map(canonicalPath))
  ])

  if (!workspaces.some((workspace) => isWithin(workspace, target))) {
    throw new Error('Local context path is outside the agent accessible workspaces')
  }
  return target
}

function parseWebUrl(value: string): string | undefined {
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return undefined
  }

  if (url.protocol === 'http:' || url.protocol === 'https:') return url.toString()
  if (url.protocol === 'file:') return undefined
  throw new Error(`Unsupported context URL protocol: ${url.protocol}`)
}

async function canonicalPath(value: string): Promise<string> {
  return await realpath(path.resolve(expandHome(value)))
}

function expandHome(value: string): string {
  if (value === '~') return os.homedir()
  return value.startsWith(`~${path.sep}`) ? path.join(os.homedir(), value.slice(2)) : value
}

function isWithin(root: string, target: string): boolean {
  const relative = path.relative(root, target)
  return relative === '' || (!relative.startsWith(`..${path.sep}`) && relative !== '..' && !path.isAbsolute(relative))
}
