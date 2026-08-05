import { describe, expect, it } from 'vitest'

import { withCyberColleagueSidebarEntry } from '../cybercolleagueNavigation'

describe('CyberColleague desktop navigation', () => {
  it('uses CyberColleague as the standalone product navigation', () => {
    expect(withCyberColleagueSidebarEntry(['assistants', 'agents', 'store', 'paintings'])).toEqual([
      'cybercolleague',
      'assistants',
      'knowledge',
      'files',
      'code_tools',
      'notes'
    ])
  })

  it('does not expose manual agents or upstream product marketplaces', () => {
    expect(withCyberColleagueSidebarEntry(['agents', 'store', 'openclaw', 'mini_app'])).toEqual([
      'cybercolleague',
      'assistants',
      'knowledge',
      'files',
      'code_tools',
      'notes'
    ])
  })
})
