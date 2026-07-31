import { constants } from 'node:fs'
import { access, mkdir, unlink, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { systemPreferences } from 'electron'

type ReadinessAdapters = {
  access: typeof access
  mkdir: typeof mkdir
  writeFile: typeof writeFile
  unlink: typeof unlink
  screenPermission: () => string
  platform: NodeJS.Platform
}

type ReadinessInput = {
  cwd: string
  pythonPath: string
  stateDir: string
  workspace: string
  ping: unknown
}

const defaultAdapters: ReadinessAdapters = {
  access,
  mkdir,
  writeFile,
  unlink,
  screenPermission: () => systemPreferences.getMediaAccessStatus('screen'),
  platform: process.platform
}

export async function checkCyberColleagueReadiness(
  input: ReadinessInput,
  adapters: ReadinessAdapters = defaultAdapters
): Promise<Record<string, unknown>> {
  const checks: Record<string, Record<string, unknown>> = {}
  const actions: string[] = []

  checks.bridge = await pathCheck(path.join(input.cwd, 'cybercolleague', 'bridge.py'), constants.R_OK, adapters)
  checks.python = {
    ok: Boolean(input.ping),
    path: input.pythonPath,
    detail: input.ping ? 'Python bridge responded to ping.' : 'Python bridge did not respond.'
  }
  checks.workspace = await pathCheck(input.workspace, constants.R_OK | constants.W_OK, adapters)
  checks.state_store = await writableDirectoryCheck(input.stateDir, adapters)

  const screenPermission = adapters.platform === 'darwin' ? adapters.screenPermission() : 'available_on_demand'
  const screenReady = !['denied', 'restricted'].includes(screenPermission)
  checks.screen_capture = {
    ok: screenReady,
    permission: screenPermission,
    backend: 'electron_desktopCapturer'
  }
  if (!screenReady) {
    actions.push('Enable Screen Recording for CyberColleague in System Settings, then restart the app.')
  } else if (screenPermission === 'not-determined') {
    actions.push('Use capture_screen once to grant Screen Recording permission when macOS asks.')
  }

  if (!checks.bridge.ok) actions.push('Restore the packaged CyberColleague Python runtime.')
  if (!checks.python.ok) actions.push('Configure a working Python 3 runtime for CyberColleague.')
  if (!checks.workspace.ok) actions.push('Choose a readable and writable agent workspace.')
  if (!checks.state_store.ok) actions.push('Choose a writable CyberColleague state directory.')

  const blockingChecks = Object.entries(checks)
    .filter(([, value]) => value.ok === false)
    .map(([name]) => name)
  return {
    ready: blockingChecks.length === 0,
    blocking_checks: blockingChecks,
    actions,
    checks,
    model_runtime: 'validated_before_agent_start'
  }
}

async function pathCheck(target: string, mode: number, adapters: ReadinessAdapters): Promise<Record<string, unknown>> {
  try {
    await adapters.access(target, mode)
    return { ok: true, path: target }
  } catch (error) {
    return { ok: false, path: target, error: error instanceof Error ? error.message : String(error) }
  }
}

async function writableDirectoryCheck(
  directory: string,
  adapters: ReadinessAdapters
): Promise<Record<string, unknown>> {
  const probe = path.join(directory, `.readiness-${process.pid}-${Date.now()}`)
  try {
    await adapters.mkdir(directory, { recursive: true, mode: 0o700 })
    await adapters.writeFile(probe, 'ok', { mode: 0o600 })
    await adapters.unlink(probe)
    return { ok: true, path: directory }
  } catch (error) {
    try {
      await adapters.unlink(probe)
    } catch {
      // The probe may never have been created.
    }
    return { ok: false, path: directory, error: error instanceof Error ? error.message : String(error) }
  }
}
