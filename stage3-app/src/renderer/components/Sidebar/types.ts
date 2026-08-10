import type { LucideIcon } from 'lucide-react'

export interface SidebarMenuItem {
  id: string
  label: string
  icon: LucideIcon
}

export type SidebarLayout = 'hidden' | 'icon' | 'vertical-card' | 'full'

export type SidebarVisibleLayout = Exclude<SidebarLayout, 'hidden'>

export interface SidebarUser {
  name: string
  avatar?: string
  onClick?: () => void
}
