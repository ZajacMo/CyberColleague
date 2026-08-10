export const SLASH_COMMANDS = [
  { name: 'new', description: 'Start a new conversation' },
  { name: 'compact', description: 'Compact conversation history' },
  { name: 'help', description: 'Show available commands' },
  { name: 'whoami', description: 'Show chat info' },
  { name: 'pause', description: 'Pause the running task' },
  { name: 'resume', description: 'Resume a paused task' },
  { name: 'stop', description: 'Stop the running task' },
  { name: 'status', description: 'Show task execution status' }
] as const

export const STEERING_COMMANDS = new Set(['pause', 'resume', 'stop', 'status'])

const COMMAND_REGEX = new RegExp(`^\\/(${SLASH_COMMANDS.map((c) => c.name).join('|')})\\b`)

export function isSlashCommand(text: string): boolean {
  return COMMAND_REGEX.test(text)
}

export function isSteeringCommand(text: string): boolean {
  const match = text.match(COMMAND_REGEX)
  return match ? STEERING_COMMANDS.has(match[1]) : false
}
