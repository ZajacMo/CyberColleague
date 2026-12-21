import type { SidebarIcon } from '@shared/data/preference/preferenceTypes'

/**
 * CyberColleague is the product shell, not an extra feature inside the
 * upstream desktop client. Keep navigation focused on the AI colleague
 * workbench and task deliverable files; upstream chat tabs and marketplaces stay hidden.
 */
export const CYBERCOLLEAGUE_PRODUCT_SIDEBAR: SidebarIcon[] = [
  'cybercolleague',
  'files'
]

export function withCyberColleagueSidebarEntry(_icons: SidebarIcon[]): SidebarIcon[] {
  return [...CYBERCOLLEAGUE_PRODUCT_SIDEBAR]
}
