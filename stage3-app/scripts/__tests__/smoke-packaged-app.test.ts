import { createRequire } from 'node:module'

import { describe, expect, it, vi } from 'vitest'

const require = createRequire(import.meta.url)
const {
  resolveExecutable,
  resolvePackagedBridge,
  resolveResourcesDir,
  verifyMacSignature
} = require('../smoke-packaged-app.js')

describe('packaged desktop smoke paths', () => {
  it('resolves the Windows x64 app and standalone bridge contract', () => {
    const executable = resolveExecutable('win32', String.raw`C:\work\stage3-app`, {})

    expect(executable).toBe(String.raw`C:\work\stage3-app\dist\win-unpacked\CyberColleague.exe`)
    expect(resolveResourcesDir(executable, 'win32')).toBe(String.raw`C:\work\stage3-app\dist\win-unpacked\resources`)
    expect(resolvePackagedBridge(executable, 'win32')).toBe(
      String.raw`C:\work\stage3-app\dist\win-unpacked\resources\cybercolleague-runtime\cybercolleague-bridge.exe`
    )
  })

  it('honors an explicit packaged executable on Windows', () => {
    expect(
      resolveExecutable('win32', String.raw`C:\work\stage3-app`, {
        CYBERCOLLEAGUE_PACKAGED_EXECUTABLE: String.raw`D:\artifacts\CyberColleague.exe`
      })
    ).toBe(String.raw`D:\artifacts\CyberColleague.exe`)
  })
})

describe('packaged desktop signature verification', () => {
  const executable = '/tmp/CyberColleague.app/Contents/MacOS/CyberColleague'

  it('rejects an invalid macOS bundle before it can pass the smoke test', () => {
    const run = vi.fn().mockReturnValue({ status: 1, stderr: 'code has no resources' })

    expect(() => verifyMacSignature(executable, 'darwin', run)).toThrow(
      'macOS app signature verification failed: /tmp/CyberColleague.app: code has no resources'
    )
  })

  it('accepts a valid locally signed macOS bundle', () => {
    const run = vi.fn().mockReturnValue({ status: 0, stderr: '' })

    expect(() => verifyMacSignature(executable, 'darwin', run)).not.toThrow()
    expect(run).toHaveBeenCalledWith(
      'codesign',
      ['--verify', '--deep', '--strict', '/tmp/CyberColleague.app'],
      expect.any(Object)
    )
  })

  it('does not require macOS signing tools on Windows', () => {
    const run = vi.fn()

    verifyMacSignature(String.raw`C:\demo\CyberColleague.exe`, 'win32', run)

    expect(run).not.toHaveBeenCalled()
  })
})
