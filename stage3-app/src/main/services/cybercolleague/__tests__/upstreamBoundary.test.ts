import fs from 'node:fs'
import path from 'node:path'

import { afterEach, describe, expect, it } from 'vitest'

import { FORBIDDEN_UPSTREAM_MODULES, isUpstreamTelemetryAllowed } from '../upstreamBoundary'

const ORIGINAL_TELEMETRY_FLAG = process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY
const STAGE3_SRC = path.resolve(process.cwd(), 'src')

function walkFiles(dir: string): string[] {
  const results: string[] = []
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      results.push(...walkFiles(fullPath))
    } else if (/\.(ts|tsx)$/.test(entry.name) && !/\.test\.(ts|tsx)$/.test(entry.name)) {
      results.push(fullPath)
    }
  }
  return results
}

function isCyberColleagueOwnedFile(filePath: string): boolean {
  const normalized = filePath.replace(/\\/g, '/')
  return (
    normalized.includes('/cybercolleague/') ||
    /CyberColleague/i.test(path.basename(filePath)) ||
    /Doubao/i.test(path.basename(filePath))
  )
}

afterEach(() => {
  if (ORIGINAL_TELEMETRY_FLAG === undefined) {
    delete process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY
  } else {
    process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY = ORIGINAL_TELEMETRY_FLAG
  }
})

describe('upstreamBoundary', () => {
  it('disables inherited Cherry Studio telemetry by default', () => {
    delete process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY
    expect(isUpstreamTelemetryAllowed()).toBe(false)

    process.env.CYBERCOLLEAGUE_ENABLE_UPSTREAM_TELEMETRY = '1'
    expect(isUpstreamTelemetryAllowed()).toBe(true)
  })

  it('prevents CyberColleague modules from importing forbidden upstream modules', () => {
    const ownedFiles = walkFiles(STAGE3_SRC).filter(isCyberColleagueOwnedFile)
    expect(ownedFiles.length).toBeGreaterThan(0)

    const violations: string[] = []
    for (const filePath of ownedFiles) {
      if (filePath.endsWith('upstreamBoundary.ts')) continue
      const source = fs.readFileSync(filePath, 'utf8')
      for (const forbidden of FORBIDDEN_UPSTREAM_MODULES) {
        if (source.includes(forbidden)) {
          violations.push(`${path.relative(STAGE3_SRC, filePath)} imports/references ${forbidden}`)
        }
      }
    }

    expect(violations).toEqual([])
  })

  it('keeps user-facing CyberColleague UI components free of Cherry Studio branding', () => {
    const uiFiles = walkFiles(path.join(STAGE3_SRC, 'renderer')).filter(isCyberColleagueOwnedFile)
    expect(uiFiles.length).toBeGreaterThan(0)

    const violations = uiFiles
      .filter((filePath) => /Cherry Studio/i.test(fs.readFileSync(filePath, 'utf8')))
      .map((filePath) => path.relative(STAGE3_SRC, filePath))

    expect(violations).toEqual([])
  })
})
