import '@testing-library/jest-dom/vitest'

import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type * as ReactI18nextModule from 'react-i18next'
import { Provider } from 'react-redux'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import toolPermissions, { toolPermissionsActions } from '../../store/toolPermissions'
import { CyberColleaguePermissionPrompt } from './CyberColleaguePermissionPrompt'

const respondToPermission = vi.fn()

vi.mock('react-i18next', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactI18nextModule>()
  return {
    ...actual,
    useTranslation: () => ({
      t: (key: string, values?: Record<string, unknown>) => {
        const messages: Record<string, string> = {
          'settings.cyberColleague.executionApprovalAllow': '允许本次操作',
          'settings.cyberColleague.executionApprovalDeny': '拒绝并停止',
          'settings.cyberColleague.executionApprovalDescription':
            '赛博同事需要使用 {{tool}} 继续工作。请确认下面的操作；未确认前任务会暂停。',
          'settings.cyberColleague.executionApprovalTitle': '任务正在等待你的确认'
        }
        let message = messages[key] || key
        for (const [name, value] of Object.entries(values || {})) {
          message = message.replaceAll(`{{${name}}}`, String(value))
        }
        return message
      }
    })
  }
})

describe('CyberColleaguePermissionPrompt', () => {
  beforeEach(() => {
    respondToPermission.mockReset()
    respondToPermission.mockResolvedValue({ success: true })
    Object.defineProperty(window, 'api', {
      configurable: true,
      value: {
        agentTools: { respondToPermission },
        getAppInfo: vi.fn().mockResolvedValue({ notesPath: '/tmp/notes' })
      }
    })
  })

  it('shows a blocked managed tool and lets the user approve it', async () => {
    const store = configureStore({ reducer: { toolPermissions } })
    store.dispatch(
      toolPermissionsActions.requestReceived({
        requestId: 'permission-1',
        toolName: 'Bash',
        toolId: 'bash',
        toolCallId: 'call-1',
        description: '执行命令',
        requiresPermissions: true,
        input: { command: 'sips -Z 1600 screen.png' },
        inputPreview: 'sips -Z 1600 screen.png',
        createdAt: 1,
        suggestions: []
      })
    )

    render(
      <Provider store={store}>
        <CyberColleaguePermissionPrompt visible />
      </Provider>
    )

    expect(screen.getByLabelText('任务正在等待你的确认')).toHaveTextContent('Bash')
    expect(screen.getByText('sips -Z 1600 screen.png')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '允许本次操作' }))
    await waitFor(() =>
      expect(respondToPermission).toHaveBeenCalledWith({
        requestId: 'permission-1',
        behavior: 'allow',
        updatedInput: { command: 'sips -Z 1600 screen.png' }
      })
    )
  })
})
