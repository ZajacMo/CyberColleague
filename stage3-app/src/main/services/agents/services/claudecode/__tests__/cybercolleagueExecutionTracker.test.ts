import { describe, expect, it, vi } from 'vitest'

import { CyberColleagueExecutionTracker, shouldTrackTool } from '../cybercolleagueExecutionTracker'

describe('CyberColleagueExecutionTracker', () => {
  it('records a successful mutating tool lifecycle with one correlation id', async () => {
    const request = vi.fn().mockResolvedValue({ recorded: true })
    const tracker = new CyberColleagueExecutionTracker('agent:session', request)

    await tracker.started('Edit', { file_path: '/workspace/a.ts', old_string: 'a', new_string: 'b' }, 'tool-1')
    await tracker.succeeded('Edit', { changed: true }, 'tool-1')

    expect(request).toHaveBeenNthCalledWith(
      1,
      'automatic_execution_update',
      expect.objectContaining({ kind: 'tool_started', tool_name: 'Edit', correlation_id: 'tool-1' }),
      'agent:session'
    )
    expect(request).toHaveBeenNthCalledWith(
      2,
      'automatic_execution_update',
      expect.objectContaining({ kind: 'tool_succeeded', tool_name: 'Edit', correlation_id: 'tool-1' }),
      'agent:session'
    )
  })

  it('records failures and truncates large error details', async () => {
    const request = vi.fn().mockResolvedValue({ recorded: true })
    const tracker = new CyberColleagueExecutionTracker('agent:session', request)

    await tracker.failed('Bash', 'x'.repeat(2000), 'tool-2')

    expect(request).toHaveBeenCalledWith(
      'automatic_execution_update',
      expect.objectContaining({
        kind: 'tool_failed',
        correlation_id: 'tool-2',
        details: 'x'.repeat(1200)
      }),
      'agent:session'
    )
  })

  it('ignores read-only and CyberColleague bookkeeping tools', () => {
    expect(shouldTrackTool('Read')).toBe(false)
    expect(shouldTrackTool('builtin_Grep')).toBe(false)
    expect(shouldTrackTool('mcp__cybercolleague__collaboration_tick')).toBe(false)
    expect(shouldTrackTool('Write')).toBe(true)
    expect(shouldTrackTool('mcp__browser__click')).toBe(true)
  })
})
