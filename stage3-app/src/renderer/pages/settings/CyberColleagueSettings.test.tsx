import '@testing-library/jest-dom/vitest'

import type * as CherryStudioUiModule from '@cherrystudio/ui'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import type * as ReactI18nextModule from 'react-i18next'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const request = vi.fn()
const execute = vi.fn()
const streamChat = vi.fn()
const selectFiles = vi.fn()
const navigate = vi.fn()
const createVoiceActivityDetector = vi.fn()
const startDoubaoVoice = vi.fn()
let voiceActivityDetectorOptions:
  | {
      onActivity: (probability: number) => void
      onSpeechEnd: (audio: Blob) => void
      onSpeechStart: () => void
    }
  | undefined
let activeOverview: Record<string, unknown>

vi.mock('./VoiceActivityCapture', () => ({
  createVoiceActivityDetector: (...args: unknown[]) => createVoiceActivityDetector(...args)
}))

vi.mock('./DoubaoVoiceCapture', () => ({
  startDoubaoVoice: (...args: unknown[]) => startDoubaoVoice(...args)
}))

vi.mock('./CyberColleaguePermissionPrompt', () => ({
  CyberColleaguePermissionPrompt: ({ visible }: { visible: boolean }) =>
    visible ? <div role="status">Managed confirmation visible</div> : null
}))

vi.mock('@renderer/context/ThemeProvider', () => ({
  useTheme: () => ({ theme: 'light' })
}))

vi.mock('@renderer/utils', () => ({
  cn: (...values: Array<string | undefined>) => values.filter(Boolean).join(' ')
}))

vi.mock('@cherrystudio/ui', async (importOriginal) => {
  const actual = await importOriginal<typeof CherryStudioUiModule>()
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
    'settings.cyberColleague.executionRunning': '正在执行',
    'settings.cyberColleague.executionCycleProgress': '第 {{cycle}} 轮 · {{action}}',
    'settings.cyberColleague.executionVerifying': '正在核验结果',
    'settings.cyberColleague.executionCancel': '停止任务',
    'settings.cyberColleague.executionInterrupted': '后台执行进程已经停止，未产生结果。请重新开始任务。',
    'settings.cyberColleague.executionStarted': '任务已开始',
    'settings.cyberColleague.executionStartFailed': '任务未能开始',
    'settings.cyberColleague.executionStartFailedDescription': '请查看上方错误并重试',
    'settings.cyberColleague.goalLabel': '你希望同事完成什么？',
    'settings.cyberColleague.goalHint': '请先告诉同事这个新任务要完成什么。',
    'settings.cyberColleague.intakeActive': '正在获取屏幕和语音',
    'settings.cyberColleague.intakeFinalizeFailed': '刚才的信息已经保存，但整理回复没有及时完成。',
    'settings.cyberColleague.intakeFinishing': '正在整理刚才的信息',
    'settings.cyberColleague.intakeFinalizingAudio': '正在完成最后一句识别',
    'settings.cyberColleague.intakeGuide': '边打开材料边自然讲解。',
    'settings.cyberColleague.intakeScreenReading': '正在读取你的屏幕',
    'settings.cyberColleague.intakeStarting': '正在连接屏幕和语音',
    'settings.cyberColleague.intakePreparingQuestions': '正在思考第一轮问题',
    'settings.cyberColleague.intakeReplyReady': '第一轮整理已完成',
    'settings.cyberColleague.intakeUnderstanding': '语音片段后台整理进度',
    'settings.cyberColleague.intakeUnderstandingActive': '后台正在整理 · 已处理 {{processed}} / {{total}} 段',
    'settings.cyberColleague.intakeUnderstandingCaughtUp': '已在后台整理全部 {{total}} 段',
    'settings.cyberColleague.intakeUnderstandingDegraded':
      '已处理 {{processed}} / {{total}} 段，其中 {{degraded}} 段将在结束时综合理解',
    'settings.cyberColleague.intakeWaitingUnderstanding': '正在理解剩余 {{pending}} 段信息',
    'settings.cyberColleague.intakeTitle': '快速了解',
    'settings.cyberColleague.intakeWindowTitle': '阶段一：信息摄取',
    'settings.cyberColleague.latestResult': '最近结果',
    'settings.cyberColleague.materialsTitle': '项目材料',
    'settings.cyberColleague.microphone': '麦克风',
    'settings.cyberColleague.microphoneConnectionFailed':
      '麦克风已有权限，但录音设备未能启动。请重试；若仍失败，请重新打开应用或切换输入设备。',
    'settings.cyberColleague.microphoneConnected': '已连接，请说话检查音量',
    'settings.cyberColleague.microphoneHearing': '正在听到你的声音',
    'settings.cyberColleague.microphoneLevel': '麦克风输入强度',
    'settings.cyberColleague.microphoneListening': '正在听你说话',
    'settings.cyberColleague.microphoneNoSignal': '还没检测到声音，请靠近麦克风说话',
    'settings.cyberColleague.microphonePaused': '已经听到，停顿后会自动整理',
    'settings.cyberColleague.microphonePermissionDenied':
      '未获得麦克风权限。请在系统设置的“隐私与安全性”中允许 CyberColleague 后重试。',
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
    'settings.cyberColleague.screenWrongSurface': '你共享的是单个窗口，因此看不到其他应用。',
    'settings.cyberColleague.sendMessage': '发送消息',
    'settings.cyberColleague.showEvidence': '查看原文依据',
    'settings.cyberColleague.slotAnswerLabel': '补充项目信息',
    'settings.cyberColleague.slotQuestions.constraint': '这项工作有哪些要求、限制或预算边界？',
    'settings.cyberColleague.slots.constraint': '要求与约束',
    'settings.cyberColleague.slots.goal': '目标结果',
    'settings.cyberColleague.start': '交给同事',
    'settings.cyberColleague.startIntake': '开始新任务',
    'settings.cyberColleague.stopVideoConversation': '停止桌面共享',
    'settings.cyberColleague.startVideoMeeting': '共享整个屏幕',
    'settings.cyberColleague.status.NEW': '准备中',
    'settings.cyberColleague.stopIntake': '结束信息摄取',
    'settings.cyberColleague.title': 'CyberColleague 工作台',
    'settings.cyberColleague.voiceLatestTranscript': '刚刚听到：{{text}}',
    'settings.cyberColleague.voiceSupplement': '用语音补充当前任务',
    'settings.cyberColleague.voiceSupplementFailed': '语音补充没有完成，请重试或使用输入框。',
    'settings.cyberColleague.voiceSupplementListening': '正在听你补充，停顿后自动发送',
    'settings.cyberColleague.voiceSupplementNotRecognized': '没有识别到这次补充，请再说一次。',
    'settings.cyberColleague.voiceSupplementStarting': '正在打开麦克风',
    'settings.cyberColleague.voiceSupplementTranscribing': '正在识别语音补充',
    'settings.cyberColleague.voiceSegmentsCollected': '已收集 {{count}} 段',
    'settings.cyberColleague.voiceTranscriptEmpty': '这次没有识别到语音内容，请确认麦克风后重新开始。',
    'settings.cyberColleague.sample.loadButton': '体验冲突核对样例',
    'settings.cyberColleague.sample.choiceHybrid': '采用混合路由方案（¥118,500 / 740 ms）',
    'settings.cyberColleague.sample.verifiedLabel': '已生成并通过本地自检：',
    'settings.cyberColleague.setup.apiKeyLabel': 'API 密钥',
    'settings.cyberColleague.setup.executionPickerLabel': '专用执行模型',
    'settings.cyberColleague.setup.intakeMissing': '读屏理解：待配置密钥',
    'settings.cyberColleague.setup.intakeReady': '读屏理解：{{model}}',
    'settings.cyberColleague.setup.saveApplyButton': '保存并立即生效'
  }
  const t = (key: string, values?: Record<string, unknown>) => {
    let message = messages[key] || key
    for (const [name, value] of Object.entries(values || {})) {
      message = message.replaceAll(`{{${name}}}`, String(value))
    }
    return message
  }
  return { ...actual, useTranslation: () => ({ t }) }
})

const { default: CyberColleagueSettings } = await import('./CyberColleagueSettings')

async function startVideoIntake() {
  const entry = await screen.findByRole('button', { name: '开始新任务' })
  await waitFor(() => expect(entry).not.toBeDisabled())
  fireEvent.click(entry)
}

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
    voiceActivityDetectorOptions = undefined
    createVoiceActivityDetector.mockReset()
    createVoiceActivityDetector.mockImplementation(async (options) => {
      voiceActivityDetectorOptions = options
      return { stop: vi.fn(async () => undefined) }
    })
    request.mockImplementation((method: string, params?: Record<string, string>) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      if (method === 'intake_research') return Promise.resolve({ ready: true, action: 'plan_task' })
      if (method === 'intake_execution_status') return Promise.resolve({ status: 'idle' })
      if (method === 'desktop_frame_ingest') {
        return Promise.resolve({ captured: true, capture: { width: 1728, height: 1117 } })
      }
      if (method === 'voice_capture_start') return Promise.resolve({ started: true })
      if (method === 'voice_capture_poll') return Promise.resolve({ segments_ingested: 0 })
      if (method === 'voice_capture_stop') {
        return Promise.resolve({ segments_ingested: 1 })
      }
      if (method === 'intake_finalize') {
        activeOverview = {
          ...activeOverview,
          conversation: [{ role: 'assistant', content: '我已经理解了课程项目和参考材料。还需要确认截止时间。' }]
        }
        return Promise.resolve({ reply: '我已经理解了课程项目和参考材料。还需要确认截止时间。' })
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
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', {
      configurable: true,
      get: () => 1728
    })
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', {
      configurable: true,
      get: () => 1117
    })
    Object.defineProperty(HTMLCanvasElement.prototype, 'getContext', {
      configurable: true,
      value: vi.fn(() => ({ drawImage: vi.fn() }))
    })
    Object.defineProperty(HTMLCanvasElement.prototype, 'toDataURL', {
      configurable: true,
      value: vi.fn(() => 'data:image/jpeg;base64,c2NyZWVu')
    })
    Object.defineProperty(window, 'webkitSpeechRecognition', {
      configurable: true,
      value: undefined
    })
    class TestMediaRecorder extends EventTarget {
      static isTypeSupported = vi.fn(() => true)
      state: RecordingState = 'inactive'

      start() {
        this.state = 'recording'
      }

      stop() {
        this.state = 'inactive'
        this.dispatchEvent(new Event('stop'))
      }
    }
    vi.stubGlobal('MediaRecorder', TestMediaRecorder)
  })

  it('checks readiness and restores the project overview', async () => {
    render(<CyberColleagueSettings />)

    expect(await screen.findByRole('status')).toHaveTextContent('运行正常')
    expect(request).toHaveBeenCalledWith('ping', undefined, 'desktop:primary')
    expect(request).toHaveBeenCalledWith('project_overview', undefined, 'desktop:primary')
  })

  it('starts the first task from the conversation instead of a separate intake form', async () => {
    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')

    fireEvent.change(input, { target: { value: '完成数据结构课程大作业。' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('brain_start', { goal: '完成数据结构课程大作业。' }, 'desktop:primary')
    )
    expect(execute).not.toHaveBeenCalled()
  })

  it('transcribes a pause-delimited voice supplement into the composer without sending it', async () => {
    activeOverview = populatedOverview()
    const stopTrack = vi.fn()
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] })
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'conversation_voice_chunk') {
        return Promise.resolve({ transcript: '补充一下，文档给老师看' })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')
    fireEvent.change(input, { target: { value: '已有文字' } })
    const voiceButton = await screen.findByRole('button', { name: '用语音补充当前任务' })
    const sendButton = screen.getByRole('button', { name: '发送消息' })
    expect(voiceButton.parentElement).toBe(sendButton.parentElement)
    expect(voiceButton.compareDocumentPosition(sendButton) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByText('settings.cyberColleague.sendHint')).not.toBeInTheDocument()

    fireEvent.click(voiceButton)
    await waitFor(() => expect(voiceActivityDetectorOptions).toBeDefined())
    act(() => voiceActivityDetectorOptions?.onSpeechEnd(new Blob(['audio'], { type: 'audio/wav' })))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'conversation_voice_chunk',
        expect.objectContaining({ data_url: expect.stringContaining('data:audio/'), mime_type: 'audio/wav' }),
        'desktop:primary'
      )
    )
    await waitFor(() => expect(input).toHaveValue('已有文字\n补充一下，文档给老师看'))
    expect(streamChat).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: '用语音补充当前任务' })).toBeEnabled()
  })

  it('shows project stages and sources without exposing internal agent configuration', async () => {
    activeOverview = populatedOverview()
    render(<CyberColleagueSettings />)

    await screen.findByLabelText('给赛博同事发送消息')
    expect(screen.getByText('快速了解')).toBeInTheDocument()
    expect(screen.queryByText('项目材料')).not.toBeInTheDocument()
    expect(screen.getByText('深入研究')).toBeInTheDocument()
    expect(screen.getByText('paper.pdf')).toBeInTheDocument()
    expect(screen.queryByLabelText('补充项目信息')).not.toBeInTheDocument()
    expect(selectFiles).not.toHaveBeenCalled()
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

  it('shows managed confirmations while a typed conversation is still executing', async () => {
    let finish!: (result: { reply: string }) => void
    streamChat.mockImplementation(
      () =>
        new Promise<{ reply: string }>((resolve) => {
          finish = resolve
        })
    )
    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')
    fireEvent.change(input, { target: { value: '实现任务看板。' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })

    expect(await screen.findByText('Managed confirmation visible')).toBeInTheDocument()
    await waitFor(() => expect(streamChat).toHaveBeenCalled())
    await act(async () => finish({ reply: '请补充任务字段。' }))
    await waitFor(() => expect(screen.queryByText('Managed confirmation visible')).not.toBeInTheDocument())
  })

  it('stops a typed task and ignores its late reply', async () => {
    let finish!: (result: { reply: string }) => void
    streamChat.mockImplementation(
      () =>
        new Promise<{ reply: string }>((resolve) => {
          finish = resolve
        })
    )
    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')
    fireEvent.change(input, { target: { value: '实现任务看板。' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })
    await waitFor(() => expect(streamChat).toHaveBeenCalled())
    fireEvent.click(await screen.findByRole('button', { name: '停止任务' }))
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_execution_cancel', undefined, 'desktop:primary'))
    await waitFor(() => expect(screen.queryByRole('button', { name: '停止任务' })).not.toBeInTheDocument())
    await act(async () => finish({ reply: '不应出现的旧回复' }))
    expect(screen.queryByText('不应出现的旧回复')).not.toBeInTheDocument()
    expect(input).toBeEnabled()
  })

  it('starts phase-one screen and voice intake from one button', async () => {
    activeOverview = populatedOverview()
    const displayStop = vi.fn()
    const displayTrack = {
      addEventListener: vi.fn(),
      stop: displayStop
    }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const microphoneStop = vi.fn()
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: microphoneStop }],
      getAudioTracks: () => [{ stop: microphoneStop }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    const { unmount } = render(<CyberColleagueSettings />)
    const entry = await screen.findByRole('button', { name: '开始新任务' })
    await waitFor(() => expect(entry).toBeEnabled())
    fireEvent.click(entry)

    expect(getDisplayMedia).toHaveBeenCalledWith({
      audio: false,
      video: { frameRate: 8, displaySurface: 'monitor' }
    })
    await waitFor(() =>
      expect(getUserMedia).toHaveBeenCalledWith({
        audio: {
          autoGainControl: true,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        },
        video: false
      })
    )
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('voice_capture_start', { source: 'renderer' }, 'desktop:primary')
    )
    await waitFor(() => expect(voiceActivityDetectorOptions).toBeDefined())
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('desktop_frame_ingest', expect.any(Object), 'desktop:primary')
    )
    expect(screen.getByRole('button', { name: '结束信息摄取' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '静音' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '同事语音' })).not.toBeInTheDocument()
    unmount()
    expect(displayStop).toHaveBeenCalled()
    expect(microphoneStop).toHaveBeenCalled()
  })

  it('keeps listening after a Doubao turn and finalizes on an explicit spoken end', async () => {
    activeOverview = populatedOverview()
    const track = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({ getTracks: () => [track], getVideoTracks: () => [track] }),
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [track], getAudioTracks: () => [track] })
      }
    })
    const stop = vi.fn(async () => undefined)
    let onTranscript!: (text: string) => void
    startDoubaoVoice.mockImplementationOnce(
      async (options: { prepare: () => Promise<boolean>; onTranscript: (text: string) => void }) => {
        expect(await options.prepare()).toBe(true)
        onTranscript = options.onTranscript
        return { stop }
      }
    )
    render(<CyberColleagueSettings />)
    await startVideoIntake()
    await screen.findByRole('button', { name: '结束信息摄取' })
    expect(request).toHaveBeenCalledWith(
      'voice_capture_start',
      { source: 'renderer', transcriber: 'doubao' },
      'desktop:primary'
    )
    expect(createVoiceActivityDetector).not.toHaveBeenCalled()

    act(() => onTranscript('截止时间是周五。'))
    expect(screen.getByText('刚刚听到：截止时间是周五。')).toBeInTheDocument()
    expect(stop).not.toHaveBeenCalled()
    act(() => onTranscript('好，先到这里。'))
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_finalize', undefined, 'desktop:primary'))
    expect(stop).toHaveBeenCalledOnce()
  })

  it('releases the shared screen and preserves the existing task when microphone permission is denied', async () => {
    activeOverview = populatedOverview()
    const stopDisplay = vi.fn()
    const getDisplayMedia = vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopDisplay }] })
    const getUserMedia = vi.fn().mockRejectedValue(new DOMException('Microphone denied', 'NotAllowedError'))
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()

    expect(await screen.findByText(/未获得麦克风权限/)).toBeInTheDocument()
    expect(stopDisplay).toHaveBeenCalledOnce()
    expect(request).not.toHaveBeenCalledWith('brain_reset', undefined, 'desktop:primary')
  })

  it('stops a display stream granted after the workbench closes', async () => {
    let grantDisplay!: (stream: Pick<MediaStream, 'getTracks'>) => void
    const getDisplayMedia = vi.fn(
      () =>
        new Promise<Pick<MediaStream, 'getTracks'>>((resolve) => {
          grantDisplay = resolve
        })
    )
    const getUserMedia = vi.fn()
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    const { unmount } = render(<CyberColleagueSettings />)
    await startVideoIntake()
    unmount()

    const stopDisplay = vi.fn()
    await act(async () => grantDisplay({ getTracks: () => [{ stop: stopDisplay } as unknown as MediaStreamTrack] }))
    expect(stopDisplay).toHaveBeenCalledOnce()
    expect(getUserMedia).not.toHaveBeenCalled()
    expect(request).not.toHaveBeenCalledWith('brain_reset', undefined, 'desktop:primary')
  })

  it('binds an emitted microphone chunk to the screen frame visible at that moment', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })
    createVoiceActivityDetector.mockImplementation(async (options) => {
      voiceActivityDetectorOptions = options
      return {
        stop: vi.fn(async () => options.onSpeechEnd(new Blob(['audio'], { type: 'audio/wav' })))
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'desktop_frame_ingest') {
        return Promise.resolve({
          captured: true,
          capture: { width: 1728, height: 1117 },
          observation: { items: [{ metadata: { capture_id: 'frame-1' } }] }
        })
      }
      if (method === 'voice_capture_chunk') {
        return Promise.resolve({ segments: ['看到这里'], segments_ingested: 1 })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('desktop_frame_ingest', expect.any(Object), 'desktop:primary')
    )
    act(() => voiceActivityDetectorOptions?.onSpeechStart())
    fireEvent.click(screen.getByRole('button', { name: '结束信息摄取' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'voice_capture_chunk',
        expect.objectContaining({
          capture_id: 'frame-1',
          data_url: expect.stringContaining('data:audio/'),
          mime_type: 'audio/wav'
        }),
        'desktop:primary'
      )
    )
  })

  it('shows honest per-segment processing and first-question progress without chat acknowledgements', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    let resolveFinalize: ((value: unknown) => void) | undefined
    const finalizePromise = new Promise((resolve) => {
      resolveFinalize = resolve
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'voice_capture_chunk') {
        return Promise.resolve({
          segments: ['先做一个 Python Demo。'],
          segments_ingested: 1,
          segments_total: 1,
          segments_processed: 0,
          segments_failed: 0,
          pending_intake: 1
        })
      }
      if (method === 'intake_status') {
        return Promise.resolve({
          segments_total: 1,
          segments_processed: 1,
          segments_understood: 0,
          segments_degraded: 1,
          segments_failed: 0,
          pending_intake: 0
        })
      }
      if (method === 'intake_finalize') return finalizePromise
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    await waitFor(() => expect(voiceActivityDetectorOptions).toBeDefined())
    act(() => voiceActivityDetectorOptions?.onSpeechEnd(new Blob(['audio'], { type: 'audio/wav' })))

    expect(await screen.findByText('后台正在整理 · 已处理 0 / 1 段')).toBeInTheDocument()
    expect(screen.queryByText('我在听，你继续。')).not.toBeInTheDocument()

    expect(await screen.findByText('已处理 1 / 1 段，其中 1 段将在结束时综合理解')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: '语音片段后台整理进度' })).toHaveAttribute('aria-valuenow', '100')

    fireEvent.click(screen.getByRole('button', { name: '结束信息摄取' }))
    expect(await screen.findByRole('progressbar', { name: '正在思考第一轮问题' })).toHaveAttribute(
      'aria-valuenow',
      '82'
    )

    await act(async () => {
      resolveFinalize?.({ reply: '我先确认截止时间。', persisted: true })
      await finalizePromise
    })
  })

  it('submits the unfinished phrase when Silero VAD is stopped', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })
    createVoiceActivityDetector.mockImplementation(async (options) => {
      voiceActivityDetectorOptions = options
      return {
        stop: vi.fn(async () => options.onSpeechEnd(new Blob(['audio'], { type: 'audio/wav' })))
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'voice_capture_chunk') {
        return Promise.resolve({ segments: ['请给我一个简单 Demo。'], segments_ingested: 1 })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'voice_capture_chunk',
        expect.objectContaining({ mime_type: 'audio/wav' }),
        'desktop:primary'
      )
    )
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_finalize', undefined, 'desktop:primary'))
    expect(await screen.findByText('我已经理解了课程项目和参考材料。还需要确认截止时间。')).toBeInTheDocument()
  })

  it('always finalizes with visible feedback when no usable speech was recognized', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'voice_capture_stop') return Promise.resolve({ segments_ingested: 0 })
      if (method === 'intake_finalize') {
        activeOverview = {
          ...activeOverview,
          conversation: [{ role: 'assistant', content: '这次没有收到可用的语音内容，请再试一次。' }]
        }
        return Promise.resolve({ reply: '这次没有收到可用的语音内容，请再试一次。' })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_finalize', undefined, 'desktop:primary'))
    expect(await screen.findByText('这次没有收到可用的语音内容，请再试一次。')).toBeInTheDocument()
  })

  it('shows and speaks only the grounded first-round question instead of the whole acknowledgement', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_finalize') {
        return Promise.resolve({
          reply: '我已经抓住任务主线。还有一个会影响开始的地方：老师与模板的格式要求冲突。',
          questions: ['老师要求 PDF、模板要求 Word，第一版以哪一项为准？'],
          persisted: true,
          checklist_ready: false,
          remaining_questions: 1
        })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    expect(
      await screen.findByText('我已经抓住任务主线。还有一个会影响开始的地方：老师与模板的格式要求冲突。')
    ).toBeInTheDocument()
    expect(screen.getByText('老师要求 PDF、模板要求 Word，第一版以哪一项为准？')).toBeInTheDocument()
    expect(request).not.toHaveBeenCalledWith('intake_execute', undefined, 'desktop:primary')
  })

  it('shows the completed reply even when the bridge overview has not persisted it yet', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_finalize') {
        return Promise.resolve({ reply: '回答已生成，即使本地持久化超时也应立即显示。', persisted: false })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    expect(await screen.findByText('回答已生成，即使本地持久化超时也应立即显示。')).toBeInTheDocument()
  })

  it('does not misreport a recording-device failure as missing permission', async () => {
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockRejectedValue(new Error('Audio device is busy'))
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      '麦克风已有权限，但录音设备未能启动。请重试；若仍失败，请重新打开应用或切换输入设备。'
    )
    expect(alert).not.toHaveTextContent('未获得麦克风权限')
    expect(displayTrack.stop).toHaveBeenCalled()
  })

  it('shows live microphone activity so the user knows speech is being captured', async () => {
    activeOverview = populatedOverview()
    const displayTrack = {
      addEventListener: vi.fn(),
      stop: vi.fn()
    }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'voice_capture_start') {
        return Promise.resolve({
          started: true,
          audio_level: 0.8,
          speech_active: true,
          has_detected_speech: true
        })
      }
      return normalRequest(method, params, sessionKey)
    })

    const { unmount } = render(<CyberColleagueSettings />)
    await startVideoIntake()

    expect(await screen.findByText('正在听到你的声音')).toBeInTheDocument()
    expect(screen.getByText('已收集 0 段')).toBeInTheDocument()
    expect(screen.getByLabelText('麦克风输入强度')).toBeInTheDocument()
    unmount()
  })

  it('ends phase one with one final reply instead of sending the whole transcript as chat', async () => {
    activeOverview = populatedOverview()
    const displayTrack = {
      addEventListener: vi.fn(),
      stop: vi.fn()
    }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('voice_capture_stop', { source: 'renderer' }, 'desktop:primary')
    )
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_finalize', undefined, 'desktop:primary'))
    expect(streamChat).not.toHaveBeenCalled()
    expect(displayTrack.stop).not.toHaveBeenCalled()
    expect(await screen.findByText('我已经理解了课程项目和参考材料。还需要确认截止时间。')).toBeInTheDocument()
    fireEvent.click(await screen.findByRole('button', { name: '停止桌面共享' }))
    expect(displayTrack.stop).toHaveBeenCalled()
    expect(await screen.findByRole('button', { name: '开始新任务' })).toBeInTheDocument()
  })

  it('keeps screen sharing and waits for a spoken stage-two answer before execution', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_finalize') {
        return Promise.resolve({
          reply: '第一轮理解完成。',
          persisted: true,
          checklist_ready: true,
          remaining_questions: 0
        })
      }
      if (method === 'intake_research') {
        if (params?.answer) return Promise.resolve({ ready: true, action: 'plan_task' })
        return Promise.resolve({ ready: false, action: 'wait_for_user', question: '深入调研后，需要先确认样本范围。' })
      }
      if (method === 'execution_answer_chunk') return Promise.resolve({ transcript: '先用本地小样本' })
      if (method === 'intake_execute') return Promise.resolve({ execution_id: 'voice-task', status: 'starting' })
      return normalRequest(method, params, sessionKey)
    })
    const { unmount } = render(<CyberColleagueSettings />)
    const entry = await screen.findByRole('button', { name: '开始新任务' })
    await waitFor(() => expect(entry).not.toBeDisabled())
    fireEvent.click(entry)
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_research', undefined, 'desktop:primary'))
    expect(await screen.findByTitle('深入调研后，需要先确认样本范围。')).toBeInTheDocument()
    expect(request).not.toHaveBeenCalledWith('intake_execute', undefined, 'desktop:primary')
    expect(displayTrack.stop).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: '停止桌面共享' })).toBeInTheDocument()
    await waitFor(() => expect(createVoiceActivityDetector).toHaveBeenCalledTimes(2))
    await act(async () => {
      voiceActivityDetectorOptions?.onSpeechEnd(new Blob(['spoken answer'], { type: 'audio/wav' }))
    })
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('intake_research', { answer: '先用本地小样本' }, 'desktop:primary')
    )
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_execute', undefined, 'desktop:primary'))
    expect(streamChat).not.toHaveBeenCalled()
    unmount()
    expect(displayTrack.stop).toHaveBeenCalled()
  })

  it('shows a transient running state until isolated intake execution returns its real result', async () => {
    activeOverview = populatedOverview()
    let resolveStatus: ((value: { execution_id: string; status: string; reply: string }) => void) | undefined
    const statusPromise = new Promise<{ execution_id: string; status: string; reply: string }>((resolve) => {
      resolveStatus = resolve
    })
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    const normalRequest = request.getMockImplementation()!
    let executionStarted = false
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_finalize') {
        return Promise.resolve({
          reply: '信息已经足够，我现在直接开始。',
          persisted: true,
          checklist_ready: true,
          remaining_questions: 0
        })
      }
      if (method === 'intake_execute') {
        executionStarted = true
        return Promise.resolve({ execution_id: 'execution-1', status: 'starting' })
      }
      if (method === 'intake_execution_status' && executionStarted) return statusPromise
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_execute', undefined, 'desktop:primary'))
    expect(request).toHaveBeenCalledWith('intake_research', undefined, 'desktop:primary')
    expect(await screen.findByText('任务已开始')).toBeInTheDocument()
    expect(screen.getByText('正在执行')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '停止任务' })).toBeInTheDocument()
    expect(request).not.toHaveBeenCalledWith('brain_start', { goal: '好的，开始执行。' }, 'desktop:primary')
    expect(streamChat).not.toHaveBeenCalledWith('好的，开始执行。', expect.any(Function), 'desktop:primary')
    expect(activeOverview.conversation).not.toContainEqual(
      expect.objectContaining({ content: expect.stringMatching(/任务已开始|正在执行/) })
    )

    await act(async () => {
      activeOverview = {
        ...activeOverview,
        conversation: [{ role: 'assistant', content: '已经开始搭建课程项目。' }]
      }
      resolveStatus?.({ execution_id: 'execution-1', status: 'completed', reply: '已经开始搭建课程项目。' })
      await statusPromise
    })

    expect(await screen.findByText('已经开始搭建课程项目。')).toBeInTheDocument()
    expect(screen.queryByText('任务已开始')).not.toBeInTheDocument()
    expect(screen.queryByText('正在执行')).not.toBeInTheDocument()
  })

  it('restores the real execution cycle and current action instead of showing an endless generic spinner', async () => {
    activeOverview = populatedOverview()
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_execution_status') {
        return Promise.resolve({
          execution_id: 'execution-progress',
          status: 'running',
          cycle: 4,
          current_action: 'verify_result'
        })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)

    expect(await screen.findByText('任务已开始')).toBeInTheDocument()
    expect(await screen.findByText('第 4 轮 · 正在核验结果')).toBeInTheDocument()
  })

  it('speaks a restored stage-two blocker and resumes execution from one pause-delimited answer', async () => {
    activeOverview = {
      ...populatedOverview(),
      conversation: [{ role: 'assistant', content: '继续使用 AutoDL 需要付费，请确认预算上限。' }]
    }
    const track = { stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [track] })
      }
    })
    const normalRequest = request.getMockImplementation()!
    let stageTwoAnswered = false
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_execution_status') {
        if (stageTwoAnswered) {
          return Promise.resolve({ execution_id: 'execution-stage-two', status: 'running' })
        }
        return Promise.resolve({
          execution_id: 'execution-stage-two',
          status: 'waiting_for_user',
          question: '继续使用 AutoDL 需要付费，请确认预算上限。',
          question_id: 'cost-1'
        })
      }
      if (method === 'execution_answer_chunk') {
        return Promise.resolve({ transcript: '可以使用 AutoDL，预算上限 20 元，超过就停止。' })
      }
      if (method === 'intake_execution_answer') {
        stageTwoAnswered = true
        return Promise.resolve({ execution_id: 'execution-stage-two', status: 'running' })
      }
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)

    expect((await screen.findAllByText('继续使用 AutoDL 需要付费，请确认预算上限。')).length).toBeGreaterThanOrEqual(2)
    await waitFor(() => expect(voiceActivityDetectorOptions).toBeDefined())
    await act(async () =>
      voiceActivityDetectorOptions?.onSpeechEnd(new Blob(['RIFF-budget-answer'], { type: 'audio/wav' }))
    )

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'execution_answer_chunk',
        expect.objectContaining({ mime_type: 'audio/wav' }),
        'desktop:primary'
      )
    )
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'intake_execution_answer',
        { answer: '可以使用 AutoDL，预算上限 20 元，超过就停止。' },
        'desktop:primary'
      )
    )
    expect(await screen.findByText('任务已开始')).toBeInTheDocument()
    expect(screen.getByText('正在执行')).toBeInTheDocument()
  })

  it('marks a failed intake execution without persisting the temporary status as conversation', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'intake_finalize') {
        return Promise.resolve({
          reply: '信息已经足够，我现在直接开始。',
          persisted: true,
          checklist_ready: true,
          remaining_questions: 0
        })
      }
      if (method === 'intake_execute') return Promise.reject(new Error('执行服务暂时不可用'))
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    fireEvent.click(await screen.findByRole('button', { name: '结束信息摄取' }))

    expect(await screen.findByText('任务未能开始')).toBeInTheDocument()
    expect(screen.getByText('请查看上方错误并重试')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('执行服务暂时不可用')
    expect(activeOverview.conversation).not.toContainEqual(
      expect.objectContaining({ content: expect.stringMatching(/任务已开始|正在执行|任务未能开始/) })
    )
  })

  it('ends phase one even while an earlier desktop frame ingest is stuck', async () => {
    activeOverview = populatedOverview()
    const displayTrack = {
      addEventListener: vi.fn(),
      stop: vi.fn()
    }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })
    const normalRequest = request.getMockImplementation()!
    request.mockImplementation((method: string, params?: Record<string, string>, sessionKey?: string) => {
      if (method === 'desktop_frame_ingest') return new Promise(() => undefined)
      return normalRequest(method, params, sessionKey)
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('desktop_frame_ingest', expect.any(Object), 'desktop:primary')
    )
    fireEvent.click(screen.getByRole('button', { name: '结束信息摄取' }))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('voice_capture_stop', { source: 'renderer' }, 'desktop:primary')
    )
    await waitFor(() => expect(request).toHaveBeenCalledWith('intake_finalize', undefined, 'desktop:primary'))
    expect(displayTrack.stop).not.toHaveBeenCalled()
    fireEvent.click(await screen.findByRole('button', { name: '停止桌面共享' }))
    expect(displayTrack.stop).toHaveBeenCalled()
    expect(await screen.findByRole('button', { name: '开始新任务' })).toBeInTheDocument()
  })

  it('keeps capturing the selected screen source without rejecting Electron surface metadata', async () => {
    activeOverview = populatedOverview()
    const displayTrack = {
      addEventListener: vi.fn(),
      getSettings: () => ({ displaySurface: 'window' }),
      stop: vi.fn()
    }
    const getDisplayMedia = vi.fn().mockResolvedValue({
      getTracks: () => [displayTrack],
      getAudioTracks: () => [],
      getVideoTracks: () => [displayTrack]
    })
    const getUserMedia = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: vi.fn() }],
      getAudioTracks: () => [{ stop: vi.fn() }]
    })
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getDisplayMedia, getUserMedia }
    })

    render(<CyberColleagueSettings />)
    await startVideoIntake()

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'desktop_frame_ingest',
        { data_url: 'data:image/jpeg;base64,c2NyZWVu', width: 1728, height: 1117 },
        'desktop:primary'
      )
    )
    expect(displayTrack.stop).not.toHaveBeenCalled()
  })

  it('uses one fresh-task entry that resets state and starts intake', async () => {
    activeOverview = populatedOverview()
    const displayTrack = { addEventListener: vi.fn(), stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getDisplayMedia: vi.fn().mockResolvedValue({
          getTracks: () => [displayTrack],
          getAudioTracks: () => [],
          getVideoTracks: () => [displayTrack]
        }),
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
          getAudioTracks: () => [{ stop: vi.fn() }]
        })
      }
    })
    render(<CyberColleagueSettings />)

    const taskEntries = await screen.findAllByRole('button', { name: '开始新任务' })
    expect(taskEntries).toHaveLength(1)
    fireEvent.click(taskEntries[0])

    await waitFor(() => expect(request).toHaveBeenCalledWith('brain_reset', undefined, 'desktop:primary'))
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('voice_capture_start', { source: 'renderer' }, 'desktop:primary')
    )
    expect(screen.queryByText('请先告诉同事这个新任务要完成什么。')).not.toBeInTheDocument()
  })

  it('shows a concise execution error without Electron IPC internals', async () => {
    activeOverview = populatedOverview()
    streamChat.mockRejectedValue(
      new Error(
        "Error invoking remote method 'cybercolleague:execute': Error: 还没有可用于自动执行的模型。请先启用一个模型。"
      )
    )

    render(<CyberColleagueSettings />)
    const input = await screen.findByLabelText('给赛博同事发送消息')
    fireEvent.change(input, { target: { value: '继续这个项目。' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })

    expect(await screen.findByRole('alert')).toHaveTextContent('还没有可用于自动执行的模型。请先启用一个模型。')
    expect(screen.getByRole('alert')).not.toHaveTextContent('Error invoking remote method')
    fireEvent.click(screen.getByRole('button', { name: '配置模型服务' }))
    expect(navigate).toHaveBeenCalledWith({ to: '/settings/provider' })
  })

  it('supports one-click sample conflict handoff and one-key setup without manual env editing', async () => {
    let configured = false
    request.mockImplementation((method: string, params?: Record<string, unknown>) => {
      if (method === 'ping') return Promise.resolve({ pong: true })
      if (method === 'intake_execution_status') return Promise.resolve({ status: 'idle' })
      if (method === 'setup_status') {
        return Promise.resolve({
          bridge_ready: true,
          intake_model: {
            configured,
            provider: 'openai',
            model: configured ? 'llama-4-scout' : '',
            base_url: 'https://api.groq.com/openai/v1'
          },
          voice_input: {
            configured,
            mode: configured ? 'cloud_whisper' : 'unconfigured',
            model: configured ? 'whisper-large-v3' : ''
          },
          execution_model: {
            configured: true,
            selectedModelId: 'deepseek:deepseek-chat',
            selectedDisplayName: 'DeepSeek · V3',
            pinnedModelId: null,
            driftError: '',
            availableModels: [
              { id: 'deepseek:deepseek-chat', displayName: 'DeepSeek · V3', provider: 'deepseek' },
              { id: 'kimi:kimi-k2', displayName: 'Kimi · K2', provider: 'kimi' }
            ]
          }
        })
      }
      if (method === 'setup_configure') {
        configured = true
        return Promise.resolve({
          bridge_ready: true,
          intake_model: {
            configured: true,
            provider: 'openai',
            model: 'llama-4-scout',
            base_url: 'https://api.groq.com/openai/v1'
          },
          voice_input: {
            configured: true,
            mode: 'cloud_whisper',
            model: 'whisper-large-v3'
          },
          execution_model: {
            configured: true,
            selectedModelId: String(params?.executionModelId || 'deepseek:deepseek-chat'),
            selectedDisplayName: 'Kimi · K2',
            pinnedModelId: String(params?.executionModelId || '') || null,
            driftError: '',
            availableModels: [
              { id: 'deepseek:deepseek-chat', displayName: 'DeepSeek · V3', provider: 'deepseek' },
              { id: 'kimi:kimi-k2', displayName: 'Kimi · K2', provider: 'kimi' }
            ]
          }
        })
      }
      if (method === 'sample_task_load') {
        activeOverview = {
          ...populatedOverview(),
          goal: '核对 Q4 上线方案与报价单红线',
          current_phase: 'deep_research',
          open_questions: ['应按混合路由还是独享版定稿？'],
          deep_questions: ['应按混合路由还是独享版定稿？'],
          materials: [
            { id: 'm1', title: 'q4_launch_plan.md', source: 'document' },
            { id: 'm2', title: 'vendor_quote_sheet.csv', source: 'spreadsheet' }
          ]
        }
        return Promise.resolve(activeOverview)
      }
      if (method === 'sample_task_resolve') {
        activeOverview = {
          ...activeOverview,
          current_phase: 'execution',
          task_status: 'DELIVERED',
          open_questions: [],
          deep_questions: [],
          sample_delivery: {
            artifact_path: '/tmp/sample-deliverables/q4_cost_latency_audit.md',
            verified: true
          }
        }
        return Promise.resolve(activeOverview)
      }
      return Promise.resolve(activeOverview)
    })

    render(<CyberColleagueSettings />)

    expect(await screen.findByText('读屏理解：待配置密钥')).toBeInTheDocument()
    const keyInput = await screen.findByLabelText('API 密钥')
    fireEvent.change(keyInput, { target: { value: 'gsk_sample_key' } })
    fireEvent.click(screen.getByRole('button', { name: '保存并立即生效' }))
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'setup_configure',
        expect.objectContaining({ preset: 'groq', apiKey: 'gsk_sample_key' }),
        'desktop:primary'
      )
    )
    expect(await screen.findByText('读屏理解：llama-4-scout')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '体验冲突核对样例' }))
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith('sample_task_load', { locale: 'zh' }, 'desktop:primary')
    )
    const hybridButton = await screen.findByRole('button', { name: '采用混合路由方案（¥118,500 / 740 ms）' })
    fireEvent.click(hybridButton)
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'sample_task_resolve',
        { choice: 'hybrid', locale: 'zh' },
        'desktop:primary'
      )
    )
    expect(await screen.findByText('/tmp/sample-deliverables/q4_cost_latency_audit.md')).toBeInTheDocument()
  })
})
