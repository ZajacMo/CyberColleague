import '@testing-library/jest-dom/vitest'

import { act, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const request = vi.fn()
const createVoiceActivityDetector = vi.fn()
let detectorOptions:
  | {
      onActivity: (level: number) => void
      onSpeechEnd: (audio: Blob) => void
      onSpeechStart: () => void
    }
  | undefined
let spokenUtterance: TestSpeechSynthesisUtterance | undefined

class TestSpeechSynthesisUtterance {
  lang = ''
  rate = 1
  pitch = 1
  voice: SpeechSynthesisVoice | null = null
  onend: (() => void) | null = null
  onerror: (() => void) | null = null

  constructor(public text: string) {}
}

vi.mock('./VoiceActivityCapture', () => ({
  createVoiceActivityDetector: (...args: unknown[]) => createVoiceActivityDetector(...args)
}))

vi.mock('@cherrystudio/ui', () => ({
  Button: ({ children, ...props }: { children: ReactNode; [key: string]: unknown }) => (
    <button type="button" {...props}>
      {children}
    </button>
  )
}))

const translate = (key: string) =>
  ({
    'settings.cyberColleague.microphoneLevel': '麦克风输入强度',
    'settings.cyberColleague.voiceAnswerFailed': '没有听清回答，请再说一次。',
    'settings.cyberColleague.voiceAnswerNotRecognized': '没有识别到回答，请再说一次。',
    'settings.cyberColleague.voiceAnswerPauseHint': '说完后自然停顿，我会自动提交。',
    'settings.cyberColleague.voiceAnswerRetry': '重新回答',
    'settings.cyberColleague.voiceQuestionHint': '问题结束后会自动开始听你的回答。',
    'settings.cyberColleague.voiceQuestionReplay': '重播问题',
    'settings.cyberColleague.voiceQuestionStates.speaking': '赛博同事正在提问',
    'settings.cyberColleague.voiceQuestionStates.starting': '正在打开麦克风',
    'settings.cyberColleague.voiceQuestionStates.listening': '正在听你的回答',
    'settings.cyberColleague.voiceQuestionStates.transcribing': '正在理解你的回答',
    'settings.cyberColleague.voiceQuestionStates.error': '语音回答没有完成'
  })[key] || key

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: translate })
}))

const { CyberColleagueVoiceQuestion } = await import('./CyberColleagueVoiceQuestion')

describe('CyberColleagueVoiceQuestion', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    detectorOptions = undefined
    spokenUtterance = undefined
    request.mockResolvedValue({ transcript: '交付一个本地 Demo', transcribed: true })
    Object.defineProperty(window, 'api', {
      configurable: true,
      value: { cyberColleague: { request } }
    })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      configurable: true,
      value: TestSpeechSynthesisUtterance
    })
    Object.defineProperty(globalThis, 'SpeechSynthesisUtterance', {
      configurable: true,
      value: TestSpeechSynthesisUtterance
    })
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: {
        cancel: vi.fn(),
        getVoices: () => [{ lang: 'zh-CN', name: 'Chinese' } as SpeechSynthesisVoice],
        speak: vi.fn((utterance: TestSpeechSynthesisUtterance) => {
          spokenUtterance = utterance
        })
      }
    })
    const track = { stop: vi.fn() }
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [track]
        })
      }
    })
    createVoiceActivityDetector.mockImplementation(async (options) => {
      detectorOptions = options
      return { stop: vi.fn().mockResolvedValue(undefined) }
    })
  })

  it('speaks the question, listens after it ends, and submits one pause-delimited answer', async () => {
    const onAnswered = vi.fn()
    render(
      <CyberColleagueVoiceQuestion question="请确认希望我交付的具体结果。" onAnswered={onAnswered} onError={vi.fn()} />
    )

    expect(await screen.findByText('赛博同事正在提问')).toBeInTheDocument()
    expect(screen.getByText('请确认希望我交付的具体结果。')).toBeInTheDocument()
    expect(spokenUtterance?.text).toBe('请确认希望我交付的具体结果。')
    expect(spokenUtterance?.lang).toBe('zh-CN')

    await act(async () => spokenUtterance?.onend?.())
    await waitFor(() => expect(detectorOptions).toBeDefined())
    act(() => detectorOptions?.onSpeechStart())
    expect(screen.getByText('正在听你的回答')).toBeInTheDocument()

    await act(async () => detectorOptions?.onSpeechEnd(new Blob(['RIFF-answer'], { type: 'audio/wav' })))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'intake_answer_chunk',
        expect.objectContaining({
          data_url: expect.stringContaining('data:audio/wav;base64,'),
          mime_type: 'audio/wav'
        }),
        'desktop:primary'
      )
    )
    await waitFor(() => expect(onAnswered).toHaveBeenCalledWith('交付一个本地 Demo'))
  })

  it('does not replay a pending question when its answer callback changes', async () => {
    const onError = vi.fn()
    const oldAnswer = vi.fn()
    const newAnswer = vi.fn()
    const { rerender } = render(
      <CyberColleagueVoiceQuestion question="确认样本范围。" onAnswered={oldAnswer} onError={onError} />
    )
    await act(async () => spokenUtterance?.onend?.())
    await waitFor(() => expect(detectorOptions).toBeDefined())
    rerender(<CyberColleagueVoiceQuestion question="确认样本范围。" onAnswered={newAnswer} onError={onError} />)
    expect(window.speechSynthesis.speak).toHaveBeenCalledTimes(1)
    expect(createVoiceActivityDetector).toHaveBeenCalledTimes(1)
    await act(async () => detectorOptions?.onSpeechEnd(new Blob(['RIFF-answer'], { type: 'audio/wav' })))
    await waitFor(() => expect(newAnswer).toHaveBeenCalledWith('交付一个本地 Demo'))
    expect(oldAnswer).not.toHaveBeenCalled()
  })

  it('routes a stage-two spoken answer through the execution transcription endpoint', async () => {
    const onAnswered = vi.fn()
    render(
      <CyberColleagueVoiceQuestion
        question="继续实验需要付费算力，请确认预算上限。"
        requestMethod="execution_answer_chunk"
        onAnswered={onAnswered}
        onError={vi.fn()}
      />
    )

    await act(async () => spokenUtterance?.onend?.())
    await waitFor(() => expect(detectorOptions).toBeDefined())
    await act(async () => detectorOptions?.onSpeechEnd(new Blob(['RIFF-budget'], { type: 'audio/wav' })))

    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        'execution_answer_chunk',
        expect.objectContaining({ mime_type: 'audio/wav' }),
        'desktop:primary'
      )
    )
    await waitFor(() => expect(onAnswered).toHaveBeenCalledWith('交付一个本地 Demo'))
  })
})
