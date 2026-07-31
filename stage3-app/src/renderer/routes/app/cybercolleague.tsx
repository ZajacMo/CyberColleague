import CyberColleaguePage from '@renderer/pages/cybercolleague/CyberColleaguePage'
import { createFileRoute } from '@tanstack/react-router'

export const Route = createFileRoute('/app/cybercolleague')({
  component: CyberColleaguePage
})
