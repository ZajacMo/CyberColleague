import { describe, expect, it } from 'vitest'

import { withCyberColleagueSidebarEntry } from '../cybercolleagueNavigation'

describe('CyberColleague desktop navigation', () => {
  it('uses CyberColleague as the standalone product navigation', () => {
    expect(withCyberColleagueSidebarEntry(['assistants', 'files'])).toEqual([
      'cybercolleague',
      'assistants',
      'knowledge',
      'files',
      'code_tools',
      'notes'
    ])
  })

  it('always returns the complete product navigation', () => {
    expect(withCyberColleagueSidebarEntry(['knowledge', 'notes'])).toEqual([
      'cybercolleague',
      'assistants',
      'knowledge',
      'files',
      'code_tools',
      'notes'
    ])
  })
})
