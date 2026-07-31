import '@testing-library/jest-dom/vitest'

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type * as ReactI18nextModule from 'react-i18next'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const request = vi.fn()
const execute = vi.fn()

vi.mock('@renderer/context/ThemeProvider', () => ({
  useTheme: () => ({ theme: 'light' })
}))

vi.mock('@renderer/utils', () => ({
  cn: (...values: Array<string | undefined>) => values.filter(Boolean).join(' ')
}))

vi.mock('react-i18next', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactI18nextModule>()
  return {
    ...actual,
    useTranslation: () => ({
      t: (key: string) =>
        (
          ({
            'settings.cyberColleague.title': 'CyberColleague 工作台',
            'settings.cyberColleague.goalLabel': '你希望同事完成什么？',
            'settings.cyberColleague.continueAutomatically': '自动继续',
            'settings.cyberColleague.orchestrationDescription': '系统会按需安排研究、执行和复核，无需手动配置。',
            'settings.cyberColleague.start': '开始任务',
            'settings.cyberColleague.ready': '运行正常',
            'settings.cyberColleague.latestResult': '最近结果'
          }) as Record<string, string>
        )[key] || key
    })
  }
})

const { default: CyberColleagueSettings } = await import('./CyberColleagueSettings')

describe('CyberColleagueSettings', () => {
  beforeEach(() => {
    request.mockReset()
    execute.mockReset()
    request.mockImplementation((method: string) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      if (method === 'brain_handoff') {
        return Promise.resolve({
          session_id: 'brain-1',
          goal: '',
          current_phase: 'quick_intake',
          task_status: 'NEW',
          pending_steps: [],
          completed_steps: []
        })
      }
      return Promise.resolve({
        session_id: 'brain-1',
        goal: '交付测试版',
        current_phase: 'quick_intake',
        task_status: 'NEW',
        pending_steps: [],
        completed_steps: []
      })
    })
    Object.defineProperty(window, 'api', {
      configurable: true,
      value: { cyberColleague: { execute, request } }
    })
  })

  it('checks readiness and restores the persistent desktop session', async () => {
    render(<CyberColleagueSettings />)

    expect(await screen.findByRole('alert')).toHaveTextContent('运行正常')
    expect(request).toHaveBeenCalledWith('ping', undefined, 'desktop:primary')
    expect(request).toHaveBeenCalledWith('brain_handoff', undefined, 'desktop:primary')
  })

  it('starts a task in the same persistent session', async () => {
    render(<CyberColleagueSettings />)
    const goal = await screen.findByLabelText('你希望同事完成什么？')

    fireEvent.change(goal, { target: { value: '交付测试版' } })
    fireEvent.click(screen.getByRole('button', { name: '开始任务' }))

    await waitFor(() => expect(request).toHaveBeenCalledWith('brain_start', { goal: '交付测试版' }, 'desktop:primary'))
    expect(execute).toHaveBeenCalledWith('开始推进当前任务。')
    expect(await screen.findByText('交付测试版')).toBeInTheDocument()
  })

  it('continues the active task automatically without exposing agent configuration', async () => {
    const nextAction = 'Collect the current workspace and essential context before planning the verified delivery.'
    execute.mockResolvedValue({
      reply: '已完成第一轮检查。',
      handoff: {
        session_id: 'brain-1',
        goal: '交付测试版',
        current_phase: 'execution',
        task_status: 'VERIFYING',
        pending_steps: [],
        completed_steps: ['检查工作区']
      }
    })
    request.mockImplementation((method: string) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      return Promise.resolve({
        session_id: 'brain-1',
        goal: '交付测试版',
        current_phase: 'quick_intake',
        task_status: 'NEW',
        pending_steps: [nextAction],
        completed_steps: []
      })
    })

    render(<CyberColleagueSettings />)

    expect(await screen.findByText(nextAction)).toHaveClass('break-words')
    expect(screen.getByText('系统会按需安排研究、执行和复核，无需手动配置。')).toBeInTheDocument()
    expect(screen.queryByText(/Agent 工作区/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '自动继续' }))

    await waitFor(() => expect(execute).toHaveBeenCalledWith('继续推进当前任务。'))
    expect(await screen.findByText('已完成第一轮检查。')).toBeInTheDocument()
  })

  it('shows a concise execution error without Electron IPC internals', async () => {
    execute.mockRejectedValue(
      new Error(
        "Error invoking remote method 'cybercolleague:execute': Error: 还没有可用于自动执行的模型。请先启用一个模型。"
      )
    )
    request.mockImplementation((method: string) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      return Promise.resolve({
        session_id: 'brain-1',
        goal: '交付测试版',
        current_phase: 'quick_intake',
        task_status: 'NEW',
        pending_steps: [],
        completed_steps: []
      })
    })

    render(<CyberColleagueSettings />)
    fireEvent.click(await screen.findByRole('button', { name: '自动继续' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('还没有可用于自动执行的模型。请先启用一个模型。')
    expect(screen.getByRole('alert')).not.toHaveTextContent('Error invoking remote method')
  })
})
