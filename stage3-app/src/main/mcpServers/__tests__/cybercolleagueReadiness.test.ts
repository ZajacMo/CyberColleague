import { describe, expect, it, vi } from 'vitest'

import { checkCyberColleagueReadiness } from '../cybercolleagueReadiness'

function adapters(overrides: Record<string, unknown> = {}) {
  return {
    access: vi.fn().mockResolvedValue(undefined),
    mkdir: vi.fn().mockResolvedValue(undefined),
    writeFile: vi.fn().mockResolvedValue(undefined),
    unlink: vi.fn().mockResolvedValue(undefined),
    screenPermission: vi.fn().mockReturnValue('granted'),
    platform: 'darwin' as NodeJS.Platform,
    ...overrides
  }
}

const input = {
  cwd: '/runtime',
  pythonPath: '/runtime/.venv/bin/python',
  stateDir: '/state',
  workspace: '/workspace',
  ping: { pong: true }
}

describe('checkCyberColleagueReadiness', () => {
  it('reports a fully ready runtime', async () => {
    const result = await checkCyberColleagueReadiness(input, adapters())

    expect(result.ready).toBe(true)
    expect(result.blocking_checks).toEqual([])
    expect(result.checks).toMatchObject({
      bridge: { ok: true },
      python: { ok: true },
      workspace: { ok: true },
      state_store: { ok: true },
      screen_capture: { ok: true, permission: 'granted' }
    })
  })

  it('turns denied screen recording into a blocking action', async () => {
    const result = await checkCyberColleagueReadiness(
      input,
      adapters({ screenPermission: vi.fn().mockReturnValue('denied') })
    )

    expect(result.ready).toBe(false)
    expect(result.blocking_checks).toContain('screen_capture')
    expect(result.actions).toContain(
      'Enable Screen Recording for CyberColleague in System Settings, then restart the app.'
    )
  })

  it('reports an unwritable state directory without throwing', async () => {
    const result = await checkCyberColleagueReadiness(
      input,
      adapters({ writeFile: vi.fn().mockRejectedValue(new Error('EACCES')) })
    )

    expect(result.ready).toBe(false)
    expect(result.blocking_checks).toContain('state_store')
    expect(result.checks).toMatchObject({ state_store: { ok: false, error: 'EACCES' } })
  })
})
