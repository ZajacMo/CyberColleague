import type { SidebarIcon } from '@shared/data/preference/preferenceTypes'

/**
 * CyberColleague is the product shell, not an extra feature inside the
 * upstream desktop client. Keep only mature surfaces that directly support
 * project work; internal agents and upstream marketplaces stay hidden.
 */
export const CYBERCOLLEAGUE_PRODUCT_SIDEBAR: SidebarIcon[] = [
  'cybercolleague',
  'assistants',
  'knowledge',
  'files',
  'code_tools',
  'notes'
]

export function withCyberColleagueSidebarEntry(_icons: SidebarIcon[]): SidebarIcon[] {
  return [...CYBERCOLLEAGUE_PRODUCT_SIDEBAR]
}
