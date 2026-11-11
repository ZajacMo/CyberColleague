import { existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'

import { afterEach, describe, expect, it, vi } from 'vitest'

import { capturePrimaryDesktop, saveSharedDesktopFrame } from '../cybercolleagueScreenCapture'

describe('capturePrimaryDesktop', () => {
  let workspace: string | undefined

  afterEach(() => {
    if (workspace) rmSync(workspace, { recursive: true, force: true })
    workspace = undefined
  })

  it('writes a private PNG from the primary Electron display', async () => {
    workspace = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-capture-'))
    const { adapters, getSources } = captureAdapters(Buffer.from('png-data'))

    const result = await capturePrimaryDesktop(workspace, adapters)

    expect(getSources).toHaveBeenCalledWith({
      types: ['screen'],
      thumbnailSize: { width: 2560, height: 1600 }
    })
    expect(result.display_id).toBe('42')
    expect(result.width).toBe(2560)
    expect(result.height).toBe(1600)
    expect(existsSync(result.path)).toBe(true)
    if (process.platform !== 'win32') {
      expect(statSync(result.path).mode & 0o777).toBe(0o600)
    }
  })

  it('keeps only the newest fifty desktop captures', async () => {
    workspace = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-capture-'))
    const captureDirectory = path.join(workspace, '.cybercolleague', 'captures', 'desktop')
    mkdirSync(captureDirectory, { recursive: true })
    for (let index = 0; index < 50; index += 1) {
      const name = `screen-000000000000${String(index).padStart(2, '0')}-old.png`
      writeFileSync(path.join(captureDirectory, name), 'old')
    }

    await capturePrimaryDesktop(workspace, captureAdapters(Buffer.from('new')).adapters)

    expect(readdirSync(captureDirectory).filter((name) => name.endsWith('.png'))).toHaveLength(50)
  })

  it('stores a frame from the user-approved display stream', async () => {
    workspace = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-shared-frame-'))

    const result = await saveSharedDesktopFrame(workspace, {
      data_url: `data:image/jpeg;base64,${Buffer.from('jpeg-data').toString('base64')}`,
      width: 1920,
      height: 1080
    })

    expect(result.display_id).toBe('shared-display-stream')
    expect(result.path).toMatch(/\.jpg$/)
    expect(result.width).toBe(1920)
    expect(result.height).toBe(1080)
    expect(existsSync(result.path)).toBe(true)
    if (process.platform !== 'win32') {
      expect(statSync(result.path).mode & 0o777).toBe(0o600)
    }
  })

  it('rejects malformed shared screen payloads', async () => {
    workspace = mkdtempSync(path.join(os.tmpdir(), 'cybercolleague-shared-frame-'))

    await expect(
      saveSharedDesktopFrame(workspace, {
        data_url: 'data:text/plain;base64,bm90LWFuLWltYWdl',
        width: 1920,
        height: 1080
      })
    ).rejects.toThrow('base64 PNG or JPEG')
  })
})

function captureAdapters(png: Buffer) {
  const thumbnail = {
    getSize: () => ({ width: 2560, height: 1600 }),
    isEmpty: () => false,
    toPNG: () => png
  }
  const getSources = vi.fn().mockResolvedValue([
    {
      display_id: '42',
      id: 'screen:42:0',
      name: 'Entire Screen',
      thumbnail
    }
  ])
  return {
    getSources,
    adapters: {
      getPrimaryDisplay: () => ({ id: 42, scaleFactor: 2, size: { width: 1280, height: 800 } }) as Electron.Display,
      getSources
    }
  }
}
