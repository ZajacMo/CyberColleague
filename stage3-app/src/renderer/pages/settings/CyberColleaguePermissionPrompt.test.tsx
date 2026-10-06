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
          'agent.askUserQuestion.submit': '提交回答',
          'agent.askUserQuestion.other': '其他',
          'agent.askUserQuestion.customPlaceholder': '输入你的回答',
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

  it('does not hide a pending request behind an already approved tool', () => {
    const store = configureStore({ reducer: { toolPermissions } })
    for (const [requestId, createdAt] of [
      ['old', 1],
      ['new', 2]
    ] as const) {
      store.dispatch(
        toolPermissionsActions.requestReceived({
          requestId,
          createdAt,
          toolName: 'Bash',
          toolId: 'bash',
          toolCallId: requestId,
          requiresPermissions: true,
          input: { command: requestId },
          inputPreview: requestId,
          suggestions: []
        })
      )
    }
    store.dispatch(
      toolPermissionsActions.requestResolved({
        requestId: 'old',
        behavior: 'allow',
        reason: 'response'
      })
    )
    render(
      <Provider store={store}>
        <CyberColleaguePermissionPrompt visible />
      </Provider>
    )

    expect(screen.getByText('new')).toBeInTheDocument()
    expect(screen.queryByText('old')).not.toBeInTheDocument()
  })

  it.each(['AskUserQuestion', 'builtin_AskUserQuestion'])('submits actual answers for %s', async (toolName) => {
    const store = configureStore({ reducer: { toolPermissions } })
    const input = {
      questions: [
        {
          header: '技术方案',
          question: '选择什么技术方案？',
          multiSelect: false,
          options: [{ label: '单文件 HTML' }, { label: 'React' }]
        }
      ]
    }
    store.dispatch(
      toolPermissionsActions.requestReceived({
        requestId: 'question-1',
        toolName,
        toolId: 'question',
        toolCallId: 'question-call',
        requiresPermissions: true,
        input,
        inputPreview: JSON.stringify(input),
        createdAt: 1,
        suggestions: []
      })
    )
    render(
      <Provider store={store}>
        <CyberColleaguePermissionPrompt visible />
      </Provider>
    )

    expect(screen.getByText('选择什么技术方案？')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '允许本次操作' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: '提交回答' })).toBeDisabled()
    fireEvent.click(screen.getByText('单文件 HTML'))
    fireEvent.click(screen.getByRole('button', { name: '提交回答' }))
    await waitFor(() =>
      expect(respondToPermission).toHaveBeenCalledWith({
        requestId: 'question-1',
        behavior: 'allow',
        updatedInput: { ...input, answers: { '选择什么技术方案？': '单文件 HTML' } }
      })
    )
  })

  it('preserves a free-text answer and restores the form when submission fails', async () => {
    const store = configureStore({ reducer: { toolPermissions } })
    const input = {
      questions: [{ header: '字段', question: '任务需要哪些字段？', multiSelect: false, options: [] }]
    }
    store.dispatch(
      toolPermissionsActions.requestReceived({
        requestId: 'custom-1',
        toolName: 'AskUserQuestion',
        toolId: 'question',
        toolCallId: 'custom-call',
        requiresPermissions: true,
        input,
        inputPreview: '',
        createdAt: 1,
        suggestions: []
      })
    )
    respondToPermission.mockResolvedValueOnce({ success: false })
    render(
      <Provider store={store}>
        <CyberColleaguePermissionPrompt visible />
      </Provider>
    )
    fireEvent.click(screen.getByText('其他'))
    fireEvent.change(screen.getByPlaceholderText('输入你的回答'), { target: { value: '标题、状态、优先级' } })
    fireEvent.click(screen.getByRole('button', { name: '提交回答' }))

    await waitFor(() =>
      expect(respondToPermission).toHaveBeenCalledWith({
        requestId: 'custom-1',
        behavior: 'allow',
        updatedInput: { ...input, answers: { '任务需要哪些字段？': '标题、状态、优先级' } }
      })
    )
    await waitFor(() => expect(screen.getByRole('button', { name: '提交回答' })).toBeEnabled())
    expect(screen.getByPlaceholderText('输入你的回答')).toHaveValue('标题、状态、优先级')
  })
})
