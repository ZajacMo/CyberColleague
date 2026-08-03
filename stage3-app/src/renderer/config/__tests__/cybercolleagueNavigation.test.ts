import { describe, expect, it } from 'vitest'

import { withCyberColleagueSidebarEntry } from '../cybercolleagueNavigation'

describe('CyberColleague desktop navigation', () => {
  it('keeps the workspace as the first persistent sidebar entry', () => {
    expect(withCyberColleagueSidebarEntry(['assistants', 'files'])).toEqual(['cybercolleague', 'assistants', 'files'])
  })

  it('does not duplicate the workspace when it is already visible', () => {
    expect(withCyberColleagueSidebarEntry(['assistants', 'cybercolleague', 'files'])).toEqual([
      'cybercolleague',
      'assistants',
      'files'
    ])
  })
})
