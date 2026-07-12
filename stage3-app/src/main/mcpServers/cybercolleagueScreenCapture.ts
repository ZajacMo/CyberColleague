import { randomUUID } from 'node:crypto'
import { mkdir, readdir, unlink, writeFile } from 'node:fs/promises'
import path from 'node:path'

import { desktopCapturer, screen } from 'electron'

const MAX_CAPTURE_DIMENSION = 3840
const MAX_SAVED_CAPTURES = 50

type CaptureAdapters = {
  getPrimaryDisplay: typeof screen.getPrimaryDisplay
  getSources: typeof desktopCapturer.getSources
}

export type DesktopCaptureResult = {
  path: string
  display_id: string
  width: number
  height: number
}

export async function capturePrimaryDesktop(
  workspace: string,
  adapters: CaptureAdapters = {
    getPrimaryDisplay: () => screen.getPrimaryDisplay(),
    getSources: (options) => desktopCapturer.getSources(options)
  }
): Promise<DesktopCaptureResult> {
  const display = adapters.getPrimaryDisplay()
  const requestedSize = fitWithinLimit(
    Math.round(display.size.width * display.scaleFactor),
    Math.round(display.size.height * display.scaleFactor)
  )
  const sources = await adapters.getSources({ types: ['screen'], thumbnailSize: requestedSize })
  const source = sources.find((item) => item.display_id === String(display.id)) || sources[0]
  if (!source || source.thumbnail.isEmpty()) {
    throw new Error('Desktop capture returned no visible screen image; check screen recording permission')
  }

  const image = source.thumbnail.toPNG()
  if (!image.length) throw new Error('Desktop capture returned an empty PNG')

  const captureDirectory = path.join(workspace, '.cybercolleague', 'captures', 'desktop')
  await mkdir(captureDirectory, { recursive: true, mode: 0o700 })
  const capturePath = path.join(captureDirectory, `screen-${Date.now()}-${randomUUID().slice(0, 8)}.png`)
  await writeFile(capturePath, image, { mode: 0o600 })
  await pruneCaptures(captureDirectory)

  const size = source.thumbnail.getSize()
  return {
    path: capturePath,
    display_id: source.display_id || String(display.id),
    width: size.width,
    height: size.height
  }
}

function fitWithinLimit(width: number, height: number): Electron.Size {
  const largest = Math.max(width, height)
  if (largest <= MAX_CAPTURE_DIMENSION) return { width, height }
  const scale = MAX_CAPTURE_DIMENSION / largest
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale))
  }
}

async function pruneCaptures(directory: string): Promise<void> {
  const entries = (await readdir(directory))
    .filter((name) => name.startsWith('screen-') && name.endsWith('.png'))
    .sort()
    .reverse()
  await Promise.all(
    entries.slice(MAX_SAVED_CAPTURES).map(async (name) => {
      try {
        await unlink(path.join(directory, name))
      } catch {
        // A concurrent cleanup may already have removed the file.
      }
    })
  )
}
