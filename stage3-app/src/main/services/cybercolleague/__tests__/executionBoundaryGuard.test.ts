import { describe, expect, it } from 'vitest'

import { evaluateManagedToolBoundary } from '../executionBoundaryGuard'

describe('evaluateManagedToolBoundary', () => {
  const workspace = 'F:\\Projects\\workspace\\task-1'

  it('allows read-only tools and internal CyberColleague MCP calls', () => {
    expect(evaluateManagedToolBoundary('Read', { file_path: 'C:\\secret\\.env' }, [workspace])).toEqual({
      decision: 'allow',
      dimension: 'routine_local'
    })
    expect(evaluateManagedToolBoundary('mcp__cybercolleague__collaboration_tick', {}, [workspace])).toEqual({
      decision: 'allow',
      dimension: 'routine_local'
    })
    expect(evaluateManagedToolBoundary('mcp__exa__web_search_exa', { query: 'test' }, [workspace])).toEqual({
      decision: 'allow',
      dimension: 'routine_local'
    })
  })

  it('allows normal file writes inside the task workspace and .env.example', () => {
    expect(evaluateManagedToolBoundary('Write', { file_path: `${workspace}\\report.md` }, [workspace])).toEqual({
      decision: 'allow',
      dimension: 'routine_local'
    })
    expect(evaluateManagedToolBoundary('Edit', { file_path: `${workspace}\\.env.example` }, [workspace])).toEqual({
      decision: 'allow',
      dimension: 'routine_local'
    })
  })

  it('requires approval for sensitive files and writes outside the workspace', () => {
    const envResult = evaluateManagedToolBoundary('Write', { file_path: `${workspace}\\.env` }, [workspace])
    expect(envResult.decision).toBe('ask')
    expect(envResult.dimension).toBe('sensitive')

    const sshResult = evaluateManagedToolBoundary('Edit', { file_path: 'C:\\Users\\alice\\.ssh\\id_ed25519' }, [
      workspace
    ])
    expect(sshResult.decision).toBe('ask')
    expect(sshResult.dimension).toBe('sensitive')

    const outsideResult = evaluateManagedToolBoundary('Write', { file_path: 'F:\\Projects\\other-repo\\index.ts' }, [
      workspace
    ])
    expect(outsideResult.decision).toBe('ask')
    expect(outsideResult.dimension).toBe('outside_workspace')
  })

  it('allows routine local development commands', () => {
    for (const command of [
      'uv run pytest',
      'python scripts/build_report.py',
      'git status -sb',
      'git diff HEAD',
      'corepack pnpm test'
    ]) {
      expect(evaluateManagedToolBoundary('Bash', { command }, [workspace])).toEqual({
        decision: 'allow',
        dimension: 'routine_local'
      })
    }
  })

  it('blocks destructive, external mutation, system, and credential commands for user approval', () => {
    expect(evaluateManagedToolBoundary('Bash', { command: 'rm -rf ./dist' }, [workspace])).toMatchObject({
      decision: 'ask',
      dimension: 'destructive'
    })
    expect(
      evaluateManagedToolBoundary('Bash', { command: 'Remove-Item -Recurse -Force ./temp' }, [workspace])
    ).toMatchObject({
      decision: 'ask',
      dimension: 'destructive'
    })
    expect(evaluateManagedToolBoundary('Bash', { command: 'git push origin master' }, [workspace])).toMatchObject({
      decision: 'ask',
      dimension: 'deploy'
    })
    expect(
      evaluateManagedToolBoundary('Bash', { command: 'curl -X POST https://api.example.com/hook -d "{}"' }, [workspace])
    ).toMatchObject({
      decision: 'ask',
      dimension: 'external_message'
    })
    expect(evaluateManagedToolBoundary('Bash', { command: 'npm install -g typescript' }, [workspace])).toMatchObject({
      decision: 'ask',
      dimension: 'spend'
    })
    expect(evaluateManagedToolBoundary('Bash', { command: 'cat ~/.ssh/id_rsa' }, [workspace])).toMatchObject({
      decision: 'ask',
      dimension: 'sensitive'
    })
  })
})
