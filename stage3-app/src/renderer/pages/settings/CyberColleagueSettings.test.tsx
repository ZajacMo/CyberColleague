import '@testing-library/jest-dom/vitest'

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import type * as ReactI18nextModule from 'react-i18next'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const request = vi.fn()
const execute = vi.fn()
const streamChat = vi.fn()
const selectFiles = vi.fn()
const navigate = vi.fn()
let activeOverview: Record<string, unknown>

vi.mock('@renderer/context/ThemeProvider', () => ({
  useTheme: () => ({ theme: 'light' })
}))

vi.mock('@renderer/utils', () => ({
  cn: (...values: Array<string | undefined>) => values.filter(Boolean).join(' ')
}))

vi.mock('@cherrystudio/ui', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@cherrystudio/ui')>()
  return {
    ...actual,
    Alert: ({ action, description, message }: { action?: ReactNode; description?: ReactNode; message?: ReactNode }) => (
      <div role="alert">
        {message}
        {description}
        {action}
      </div>
    )
  }
})

vi.mock('react-i18next', async (importOriginal) => {
  const actual = await importOriginal<typeof ReactI18nextModule>()
  const messages: Record<string, string> = {
    'settings.cyberColleague.addMaterial': '添加材料',
    'settings.cyberColleague.answerThis': '回答',
    'settings.cyberColleague.beginResearch': '开始深入研究',
    'settings.cyberColleague.configureModel': '配置模型服务',
    'settings.cyberColleague.conversationInputLabel': '给赛博同事发送消息',
    'settings.cyberColleague.conversationTitle': '协作对话',
    'settings.cyberColleague.correctThis': '修正',
    'settings.cyberColleague.continueAutomatically': '自动继续',
    'settings.cyberColleague.continueResearch': '继续深入研究',
    'settings.cyberColleague.desktopAccess': '桌面读取',
    'settings.cyberColleague.desktopNotTested': '尚未验证是否可以读取桌面',
    'settings.cyberColleague.desktopReady': '已成功读取桌面',
    'settings.cyberColleague.desktopTesting': '正在读取当前桌面',
    'settings.cyberColleague.goalLabel': '你希望同事完成什么？',
    'settings.cyberColleague.intakeTitle': '快速了解',
    'settings.cyberColleague.latestResult': '最近结果',
    'settings.cyberColleague.materialsTitle': '项目材料',
    'settings.cyberColleague.microphone': '麦克风',
    'settings.cyberColleague.microphoneConnected': '已连接，请说话检查音量',
    'settings.cyberColleague.microphoneWaiting': '正在等待设备连接',
    'settings.cyberColleague.newTask': '开始新任务',
    'settings.cyberColleague.operationFailed': '这轮工作没有完成',
    'settings.cyberColleague.orchestrationDescription': '系统会在后台按需协作，无需手动创建或配置 Agent。',
    'settings.cyberColleague.organizeUnderstanding': '整理当前理解',
    'settings.cyberColleague.phaseNames.deep_research': '深入研究',
    'settings.cyberColleague.phaseNames.execution': '执行与验证',
    'settings.cyberColleague.phaseNames.quick_intake': '快速了解',
    'settings.cyberColleague.ready': '运行正常',
    'settings.cyberColleague.refreshDesktopCapture': '刷新',
    'settings.cyberColleague.replaceTask': '确认开始新任务',
    'settings.cyberColleague.researchTitle': '深入研究',
    'settings.cyberColleague.resume': '恢复并刷新任务',
    'settings.cyberColleague.saveAnswer': '保存补充',
    'settings.cyberColleague.saveCorrection': '保存修正',
    'settings.cyberColleague.showEvidence': '查看原文依据',
    'settings.cyberColleague.slotAnswerLabel': '补充项目信息',
    'settings.cyberColleague.slotQuestions.constraint': '这项工作有哪些要求、限制或预算边界？',
    'settings.cyberColleague.slots.constraint': '要求与约束',
    'settings.cyberColleague.slots.goal': '目标结果',
    'settings.cyberColleague.start': '交给同事',
    'settings.cyberColleague.startVideoMeeting': '共享屏幕会面',
    'settings.cyberColleague.status.NEW': '准备中',
    'settings.cyberColleague.title': 'CyberColleague 工作台'
  }
  return {
    ...actual,
    useTranslation: () => ({
      t: (key: string) => messages[key] || key
    })
  }
})

const { default: CyberColleagueSettings } = await import('./CyberColleagueSettings')

function emptyOverview() {
  return {
    session_id: 'brain-1',
    goal: '',
    current_phase: 'quick_intake',
    task_status: 'NEW',
    pending_steps: [],
    completed_steps: [],
    checklist: null,
    progress: { filled: 0, total: 0 },
    missing_questions: [],
    deep_questions: [],
    materials: [],
    research_findings: [],
    conversation: []
  }
}

function populatedOverview() {
  return {
    session_id: 'brain-1',
    goal: '复现论文 baseline',
    current_phase: 'quick_intake',
    task_status: 'NEW',
    pending_steps: ['确认实验约束'],
    completed_steps: [],
    checklist: {
      goal: '复现论文 baseline',
      slots: [
        { key: 'goal', description: 'Goal', status: 'filled', value: '复现论文 baseline' },
        { key: 'constraint', description: 'Constraints', status: 'empty', value: '' }
      ],
      summaries: []
    },
    progress: { filled: 1, total: 2 },
    missing_questions: ['实验需要遵守哪些约束？'],
    deep_questions: [],
    materials: [
      {
        id: 'paper-1',
        title: 'paper.pdf',
        source: 'pdf',
        role: 'reference',
        uri_or_path: '/tmp/paper.pdf',
        depth: 'studied',
        pinned: true,
        read_status: 'studied',
        read_note: ''
      }
    ],
    research_findings: [
      {
        item_id: 'paper-1',
        title: 'paper.pdf',
        summary: '论文报告的主要指标是 91.2%。',
        source: 'pdf',
        uri_or_path: '/tmp/paper.pdf',
        read_ok: true,
        read_note: '',
        evidence_excerpt: '论文正文：相同测试集上的 accuracy 为 91.2%。',
        analysis_ok: true
      }
    ],
    conversation: []
  }
}

describe('CyberColleagueSettings', () => {
  beforeEach(() => {
    request.mockReset()
    execute.mockReset()
    streamChat.mockReset()
    selectFiles.mockReset()
    navigate.mockReset()
    activeOverview = emptyOverview()
    request.mockImplementation((method: string, params?: Record<string, string>) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      if (method === 'desktop_capture_test') {
        return Promise.resolve({ captured: true, capture: { width: 1728, height: 1117 } })
      }
      if (method === 'brain_start') {
        activeOverview = { ...populatedOverview(), goal: params?.goal || '' }
        return Promise.resolve(activeOverview)
      }
      if (method === 'answer_checklist') {
        activeOverview = {
          ...activeOverview,
          checklist: {
            ...(activeOverview.checklist as Record<string, unknown>),
            slots: [
              { key: 'goal', description: 'Goal', status: 'filled', value: '复现论文 baseline' },
              { key: 'constraint', description: 'Constraints', status: 'filled', value: params?.text || '' }
            ]
          },
          progress: { filled: 2, total: 2 },
          missing_questions: []
        }
        return Promise.resolve(activeOverview)
      }
      if (method === 'brain_phase') {
        activeOverview = { ...activeOverview, current_phase: 'deep_research' }
        return Promise.resolve({ phase: 'deep_research' })
      }
      return Promise.resolve(activeOverview)
    })
    execute.mockResolvedValue({ reply: '已整理并核对当前理解。' })
    streamChat.mockResolvedValue({ reply: '收到，我们继续。' })
    selectFiles.mockResolvedValue(null)
    Object.defineProperty(window, 'api', {
      configurable: true,
      value: {
        cyberColleague: { execute, request, streamChat },
        file: { select: selectFiles }
      }
    })
    Object.defineProperty(window, 'navigate', {
      configurable: true,
      value: navigate
    })
  })

  it('checks readiness and restores the project overview', async () => {
    render(<CyberColleagueSettings />)

    expect(await screen.findByRole('status')).toHaveTextContent('运行正常')
    expect(request).toHaveBeenCalledWith('ping', undefined, 'desktop:primary')
    expect(request).toHaveBeenCalledWith('project_overview', undefined, 'desktop:primary')
  })

  it('starts in quick intake without jumping straight to execution', async () => {
    render(<CyberColleagueSettings />)
    const goal = await screen.findByLabelText('你希望同事完成什么？')

    fireEvent.change(goal, { target: { value: '复现论文 baseline' } })
    fireEvent.click(screen.getByRole('button', { name: '交给同事' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('brain_start', { goal: '复现论文 baseline' }, 'desktop:primary')
    )
    expect(execute).not.toHaveBeenCalled()
    expect(await screen.findByText('要求与约束')).toBeInTheDocument()
    expect(screen.getAllByText('paper.pdf')).toHaveLength(2)
  })

  it('shows understood facts and saves a precise missing answer', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    expect(await screen.findByText('论文报告的主要指标是 91.2%。')).toBeInTheDocument()
    fireEvent.change(await screen.findByLabelText('补充项目信息'), {
      target: { value: '使用论文公开测试集，花钱前先询问我。' }
    })
    fireEvent.click(screen.getByRole('button', { name: '保存补充' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'answer_checklist',
        { slot_key: 'constraint', text: '使用论文公开测试集，花钱前先询问我。' },
        'desktop:primary'
      )
    )
    expect(await screen.findByText('使用论文公开测试集，花钱前先询问我。')).toBeInTheDocument()
  })

  it('keeps a visible streaming conversation with the colleague', async () => {
    activeOverview = populatedOverview()
    streamChat.mockImplementation(async (text: string, onChunk: (chunk: string) => void) => {
      onChunk('收到，')
      onChunk('我们先核对评估口径。')
      activeOverview = {
        ...activeOverview,
        conversation: [
          { role: 'user', content: text },
          { role: 'assistant', content: '收到，我们先核对评估口径。' }
        ]
      }
      return { reply: '收到，我们先核对评估口径。' }
    })

    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')
    fireEvent.change(input, { target: { value: '先确认论文里的评估设置。' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })

    await waitFor(() =>
      expect(streamChat).toHaveBeenCalledWith('先确认论文里的评估设置。', expect.any(Function), 'desktop:primary')
    )
    expect(await screen.findByText('收到，我们先核对评估口径。')).toBeInTheDocument()
  })

  it('opens a screen-sharing meeting and requests the desktop and microphone without the camera', async () => {
    activeOverview = populatedOverview()
    const audioStop = vi.fn()
    const displayStop = vi.fn()
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: audioStop }],
      getAudioTracks: () => [{ enabled: true }],
      getVideoTracks: () => []
    })
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: displayStop }],
      getAudioTracks: () => [],
      getVideoTracks: () => [{ addEventListener: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    const { unmount } = render(<CyberColleagueSettings />)
    fireEvent.click((await screen.findAllByRole('button', { name: '共享屏幕会面' }))[0])

    await waitFor(() => expect(getUserMedia).toHaveBeenCalledWith({ audio: true, video: false }))
    expect(getDisplayMedia).toHaveBeenCalledWith({ audio: false, video: { frameRate: 8 } })
    unmount()
    expect(audioStop).toHaveBeenCalled()
    expect(displayStop).toHaveBeenCalled()
  })

  it('verifies desktop capture from the floating meeting window', async () => {
    activeOverview = populatedOverview()
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [],
      getAudioTracks: () => [],
      getVideoTracks: () => []
    })
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [],
      getAudioTracks: () => [],
      getVideoTracks: () => [{ addEventListener: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    render(<CyberColleagueSettings />)
    fireEvent.click((await screen.findAllByRole('button', { name: '共享屏幕会面' }))[0])

    await waitFor(() => expect(request).toHaveBeenCalledWith('desktop_capture_test', undefined, 'desktop:primary'))
    expect(await screen.findByText('已成功读取桌面')).toBeInTheDocument()
  })

  it('lets the user correct a fact that was already understood', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    fireEvent.click((await screen.findAllByRole('button', { name: '修正' }))[0])
    const answer = screen.getByLabelText('补充项目信息')
    expect(answer).toHaveValue('复现论文 baseline')
    fireEvent.change(answer, { target: { value: '复现 Knapsack 论文的完整 baseline' } })
    fireEvent.click(screen.getByRole('button', { name: '保存修正' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'answer_checklist',
        { slot_key: 'goal', text: '复现 Knapsack 论文的完整 baseline' },
        'desktop:primary'
      )
    )
  })

  it('shows the source excerpt behind a research finding', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    fireEvent.click(await screen.findByRole('button', { name: '查看原文依据' }))

    expect(screen.getByText('论文正文：相同测试集上的 accuracy 为 91.2%。')).toBeInTheDocument()
  })

  it('can replace a restored task without exposing internal session management', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    fireEvent.click(await screen.findByRole('button', { name: '开始新任务' }))
    fireEvent.change(screen.getByLabelText('你希望同事完成什么？'), {
      target: { value: '验证另一篇论文' }
    })
    fireEvent.click(screen.getByRole('button', { name: '确认开始新任务' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('brain_start', { goal: '验证另一篇论文' }, 'desktop:primary')
    )
    expect(execute).not.toHaveBeenCalled()
  })

  it('enters deep research explicitly and keeps internal agents hidden', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    fireEvent.click(await screen.findByRole('button', { name: '开始深入研究' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('brain_phase', { phase: 'deep_research' }, 'desktop:primary')
    )
    expect(execute).toHaveBeenCalledWith(expect.stringContaining('不要开始执行项目'))
    expect(screen.queryByText(/Agent 工作区/)).not.toBeInTheDocument()
  })

  it('shows a concise execution error without Electron IPC internals', async () => {
    activeOverview = populatedOverview()
    execute.mockRejectedValue(
      new Error(
        "Error invoking remote method 'cybercolleague:execute': Error: 还没有可用于自动执行的模型。请先启用一个模型。"
      )
    )

    render(<CyberColleagueSettings />)
    fireEvent.click(await screen.findByRole('button', { name: '整理当前理解' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('还没有可用于自动执行的模型。请先启用一个模型。')
    expect(screen.getByRole('alert')).not.toHaveTextContent('Error invoking remote method')
    fireEvent.click(screen.getByRole('button', { name: '配置模型服务' }))
    expect(navigate).toHaveBeenCalledWith({ to: '/settings/provider' })
  })
})
