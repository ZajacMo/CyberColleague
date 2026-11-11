export const CYBERCOLLEAGUE_DESKTOP_SESSION_KEY = 'desktop:primary'
export const CYBERCOLLEAGUE_WORKSPACE_ROUTE = '/app/cybercolleague'

export type DoubaoVoiceEvent =
  | { type: 'audio'; data: string }
  | { type: 'speech-start' }
  | { type: 'transcript'; text: string }
  | { type: 'reply'; text: string }
  | { type: 'error'; message: string }
