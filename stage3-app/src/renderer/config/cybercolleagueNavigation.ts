import type { SidebarIcon } from '@shared/data/preference/preferenceTypes'

export function withCyberColleagueSidebarEntry(icons: SidebarIcon[]): SidebarIcon[] {
  return ['cybercolleague', ...icons.filter((icon) => icon !== 'cybercolleague')]
}
