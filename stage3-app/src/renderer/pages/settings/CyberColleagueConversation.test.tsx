import '@testing-library/jest-dom/vitest'

import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ConversationThread } from './CyberColleagueConversation'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
afterEach(() => vi.restoreAllMocks())

describe('ConversationThread', () => {
  it('scrolls only its own history without moving the surrounding workbench', () => {
    vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(420)
    const scrollIntoView = vi.fn()
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', { configurable: true, value: scrollIntoView })
    const { rerender } = render(<ConversationThread turns={[{ role: 'user', content: '第一轮需求' }]} />)
    expect(screen.getByRole('log').scrollTop).toBe(420)
    rerender(
      <ConversationThread
        turns={[
          { role: 'user', content: '第一轮需求' },
          { role: 'assistant', content: '最新回复' }
        ]}
      />
    )
    expect(screen.getByRole('log').scrollTop).toBe(420)
    expect(scrollIntoView).not.toHaveBeenCalled()
  })
})
