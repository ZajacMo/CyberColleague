import { describe, expect, it } from 'vitest'

import { withCyberColleagueSidebarEntry } from '../cybercolleagueNavigation'

describe('CyberColleague desktop navigation', () => {
  it('uses CyberColleague workbench and deliverable files as the focused product shell', () => {
    expect(withCyberColleagueSidebarEntry(['assistants', 'files'])).toEqual([
      'cybercolleague',
      'files'
    ])
  })

  it('excludes inherited upstream chat client tabs from product navigation', () => {
    const entries = withCyberColleagueSidebarEntry(['knowledge', 'notes', 'assistants', 'code_tools'])
    expect(entries).toEqual(['cybercolleague', 'files'])
    expect(entries).not.toContain('assistants')
    expect(entries).not.toContain('knowledge')
    expect(entries).not.toContain('code_tools')
    expect(entries).not.toContain('notes')
  })
})
