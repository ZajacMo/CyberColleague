import CyberColleagueSettings from '@renderer/pages/settings/CyberColleagueSettings'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/settings/cybercolleague')({
  component: CyberColleagueSettings
})
