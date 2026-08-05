import { createRequire } from 'node:module'

import { describe, expect, it } from 'vitest'

const require = createRequire(import.meta.url)
const { resolveExecutable, resolvePackagedBridge, resolveResourcesDir } = require('../smoke-packaged-app.js')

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
