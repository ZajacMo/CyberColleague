import { Alert, Button } from '@cherrystudio/ui'
import { useTheme } from '@renderer/context/ThemeProvider'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import type { TFunction } from 'i18next'
import { MessageCircle, RotateCcw, Settings2 } from 'lucide-react'
import { type FC, useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SettingsContentColumn, SettingTitle } from '.'
import { CyberColleagueComposerVoice } from './CyberColleagueComposerVoice'
import {
  type ConversationActivity,
  ConversationComposer,
  ConversationThread,
  type ConversationTurn
} from './CyberColleagueConversation'
import { CyberColleagueMeetingRoom, type IntakeFinalizeResponse } from './CyberColleagueMeetingRoom'
import { CyberColleaguePermissionPrompt } from './CyberColleaguePermissionPrompt'
import {
  CyberColleagueSetupCard,
  type QuickSetupPayload,
  type SetupStatusSnapshot,
  toSetupStatusSnapshot
} from './CyberColleagueSetupCard'
import { CyberColleagueVoiceQuestion } from './CyberColleagueVoiceQuestion'
import { CyberColleagueWorkbench, type ProjectSnapshot, toProjectSnapshot } from './CyberColleagueWorkbench'

type ProjectOverview = ProjectSnapshot

type IntakeExecutionStatus = {
  executionId: string
  status: 'idle' | 'starting' | 'running' | 'waiting_for_user' | 'completed' | 'failed' | 'cancelled'
  reply: string
  error: string
  question: string
  questionId: string
  cycle: number
  currentAction: string
}

type VoiceQuestion = {
  id: number
  text: string
  round: 'intake' | 'research' | 'execution'
}

const EMPTY_OVERVIEW = toProjectSnapshot(null)

const CyberColleagueSettings: FC = () => {
  const { t, i18n } = useTranslation()
  const translationRef = useRef(t)
  translationRef.current = t
  const { theme } = useTheme()
  const [overview, setOverview] = useState<ProjectOverview>(EMPTY_OVERVIEW)
  const [setupStatus, setSetupStatus] = useState<SetupStatusSnapshot | null>(null)
  const [sampleArtifactPath, setSampleArtifactPath] = useState('')
  const [ready, setReady] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [chatInput, setChatInput] = useState('')
  const [streamingReply, setStreamingReply] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [newTaskPending, setNewTaskPending] = useState(false)
  const [executionActivity, setExecutionActivity] = useState<ConversationActivity>()
  const [executionId, setExecutionId] = useState('')
  const [executionProgress, setExecutionProgress] = useState('')
  const [voiceQuestion, setVoiceQuestion] = useState<VoiceQuestion>()
  const chatTurnRef = useRef(0)

  const loadOverview = useCallback(async () => {
    const restored = await window.api.cyberColleague.request(
      'project_overview',
      undefined,
      CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
    )
    const next = toOverview(restored)
    setOverview(next)
    return next
  }, [])

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [ping, restored, execution, setup] = await Promise.all([
        window.api.cyberColleague.request('ping', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY),
        window.api.cyberColleague.request('project_overview', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY),
        window.api.cyberColleague.request('intake_execution_status', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY),
        window.api.cyberColleague
          .request('setup_status', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
          .catch(() => null)
      ])
      const executionStatus = toIntakeExecutionStatus(execution)
      setReady(isPong(ping))
      setOverview(toOverview(restored))
      setSetupStatus(toSetupStatusSnapshot(setup))
      setNewTaskPending(false)
      setVoiceQuestion(undefined)
      if (executionStatus.status === 'starting' || executionStatus.status === 'running') {
        setExecutionId(executionStatus.executionId)
        setExecutionActivity('running')
        setExecutionProgress(formatExecutionProgress(executionStatus, translationRef.current))
        setChatLoading(true)
      } else if (executionStatus.status === 'waiting_for_user' && executionStatus.question) {
        setExecutionId(executionStatus.executionId)
        setExecutionActivity(undefined)
        setChatLoading(false)
        setVoiceQuestion({ id: Date.now(), text: executionStatus.question, round: 'execution' })
      } else {
        setExecutionId('')
        setExecutionActivity(undefined)
        setExecutionProgress('')
        setChatLoading(false)
        if (executionStatus.status === 'failed' && executionStatus.error) setError(executionStatus.error)
      }
    } catch (caught) {
      setReady(false)
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const applyVoiceTranscript = useCallback((transcript: string) => {
    const spokenText = transcript.trim()
    if (!spokenText) return

    setChatInput((current) => {
      const existingText = current.trimEnd()
      return existingText ? `${existingText}\n${spokenText}` : spokenText
    })
  }, [])

  const sendConversationMessage = async (messageOverride?: string) => {
    const message = (messageOverride ?? chatInput).trim()
    if (!message || chatLoading) return
    const turnId = ++chatTurnRef.current

    const startingTurns = newTaskPending ? [] : overview.conversation
    const optimisticTurns: ConversationTurn[] = [...startingTurns, { role: 'user', content: message }]
    setOverview((current) => ({ ...current, conversation: optimisticTurns }))
    setChatInput('')
    setStreamingReply('')
    setChatLoading(true)
    setError('')
    setExecutionActivity(undefined)
    setVoiceQuestion(undefined)

    let streamed = ''
    try {
      if (newTaskPending || !overview.goal) {
        await window.api.cyberColleague.request('brain_start', { goal: message }, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      }
      const result = toExecutionResult(
        await window.api.cyberColleague.streamChat(
          message,
          (chunk) => {
            if (turnId !== chatTurnRef.current) return
            streamed += chunk
            setStreamingReply(streamed)
          },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
      )
      if (turnId !== chatTurnRef.current) return
      const reply = result.reply || streamed
      const fallbackTurns: ConversationTurn[] = reply
        ? [...optimisticTurns, { role: 'assistant', content: reply }]
        : optimisticTurns
      const restored = await loadOverview()
      if (restored.conversation.length < fallbackTurns.length) {
        setOverview({ ...restored, conversation: fallbackTurns })
      }
      setNewTaskPending(false)
      setReady(true)
    } catch (caught) {
      if (turnId !== chatTurnRef.current) return
      setOverview((current) => ({ ...current, conversation: startingTurns }))
      setChatInput(message)
      setError(toMessage(caught))
    } finally {
      if (turnId === chatTurnRef.current) {
        setStreamingReply('')
        setChatLoading(false)
      }
    }
  }

  const prepareNewTaskIntake = async (): Promise<boolean> => {
    if (chatLoading) return false
    if (newTaskPending) return true
    setLoading(true)
    setChatLoading(true)
    setError('')
    try {
      await window.api.cyberColleague.request('brain_reset', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      setNewTaskPending(true)
      setOverview(EMPTY_OVERVIEW)
      setSampleArtifactPath('')
      setChatInput('')
      setStreamingReply('')
      setExecutionActivity(undefined)
      setExecutionProgress('')
      setExecutionId('')
      setVoiceQuestion(undefined)
      return true
    } catch (caught) {
      setNewTaskPending(false)
      setError(toMessage(caught))
      return false
    } finally {
      setLoading(false)
      setChatLoading(false)
    }
  }

  const saveQuickSetup = async (payload: QuickSetupPayload) => {
    setError('')
    try {
      const nextSetup = await window.api.cyberColleague.request(
        'setup_configure',
        payload,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      setSetupStatus(toSetupStatusSnapshot(nextSetup))
      setReady(true)
    } catch (caught) {
      setError(toMessage(caught))
    }
  }

  const loadSampleHandoff = async () => {
    if (chatLoading) return
    setLoading(true)
    setError('')
    setSampleArtifactPath('')
    try {
      const locale = i18n?.language?.toLowerCase().startsWith('en') ? 'en' : 'zh'
      const next = await window.api.cyberColleague.request(
        'sample_task_load',
        { locale },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      setOverview(toOverview(next))
      setNewTaskPending(false)
      setVoiceQuestion(undefined)
      setReady(true)
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const resolveSampleHandoff = async (choice: 'hybrid' | 'waiver') => {
    if (chatLoading) return
    setLoading(true)
    setError('')
    try {
      const locale = i18n?.language?.toLowerCase().startsWith('en') ? 'en' : 'zh'
      const result = await window.api.cyberColleague.request(
        'sample_task_resolve',
        { choice, locale },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      setOverview(toOverview(result))
      if (isRecord(result) && isRecord(result.sample_delivery)) {
        setSampleArtifactPath(textValue(result.sample_delivery.artifact_path))
      }
      setVoiceQuestion(undefined)
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const executeReadyIntake = async () => {
    if (chatLoading) return
    setExecutionActivity('running')
    setExecutionProgress(t('settings.cyberColleague.executionRunning'))
    setChatLoading(true)
    setError('')
    try {
      const status = toIntakeExecutionStatus(
        await window.api.cyberColleague.request('intake_execute', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      )
      if (!status.executionId || !['starting', 'running'].includes(status.status)) {
        throw new Error(status.error || t('settings.cyberColleague.executionInterrupted'))
      }
      setExecutionId(status.executionId)
    } catch (caught) {
      setExecutionId('')
      setExecutionActivity('failed')
      setExecutionProgress('')
      setError(toMessage(caught))
      setChatLoading(false)
    }
  }

  const cancelExecution = async () => {
    try {
      await window.api.cyberColleague.request('intake_execution_cancel', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      chatTurnRef.current++
      setStreamingReply('')
    } catch (caught) {
      setError(toMessage(caught))
      return
    }
    setExecutionId('')
    setExecutionActivity(undefined)
    setExecutionProgress('')
    setChatLoading(false)
    setError('')
  }

  useEffect(() => {
    if (!chatLoading || executionId) return
    let disposed = false
    let polling = false
    const timer = window.setInterval(async () => {
      if (disposed || polling) return
      polling = true
      try {
        const value = await window.api.cyberColleague.request(
          'project_overview',
          undefined,
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
        if (!disposed) {
          const snapshot = toOverview(value)
          setOverview((current) => ({ ...snapshot, conversation: current.conversation }))
        }
      } catch {
        // The active turn reports its own error; a progress refresh must not interrupt it.
      } finally {
        polling = false
      }
    }, 2000)
    return () => {
      disposed = true
      window.clearInterval(timer)
    }
  }, [chatLoading, executionId])

  const continueResearch = async (answer?: string) => {
    const turnId = ++chatTurnRef.current
    let handedToExecution = false
    setChatLoading(true)
    setExecutionProgress(t('settings.cyberColleague.executionStudyingMaterial'))
    try {
      const result = await window.api.cyberColleague.request(
        'intake_research',
        answer ? { answer } : undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      if (turnId !== chatTurnRef.current) return
      const restored = await loadOverview()
      if (turnId !== chatTurnRef.current) return
      const question = isRecord(result) ? textValue(result.question).trim() : ''
      if (question) {
        setOverview(appendAssistantReply(restored, question))
        setVoiceQuestion({ id: Date.now(), text: question, round: 'research' })
      } else if (isRecord(result) && result.ready === true) {
        setVoiceQuestion(undefined)
        handedToExecution = true
        await executeReadyIntake()
        return
      } else {
        throw new Error(t('settings.cyberColleague.researchNotReady'))
      }
    } finally {
      if (turnId === chatTurnRef.current && !handedToExecution) {
        setChatLoading(false)
        setExecutionProgress('')
      }
    }
  }

  const completeIntakeRound = async (result: IntakeFinalizeResponse) => {
    const reply = textValue(result.reply).trim()
    if (reply) setOverview((current) => appendAssistantReply(current, reply))
    try {
      const restored = await loadOverview()
      if (reply) setOverview(appendAssistantReply(restored, reply))
    } catch (caught) {
      if (!reply) throw caught
    }
    setNewTaskPending(false)
    setReady(true)

    const remainingQuestions = Math.max(0, Number(result.remaining_questions || 0))
    const spokenQuestion = result.questions?.find((question) => question.trim())?.trim()
    if (remainingQuestions > 0 && (spokenQuestion || reply)) {
      // The conversation keeps the short acknowledgement for continuity, but
      // speech should sound like a colleague asking one direct question—not
      // like a screen reader reciting the entire status message.
      setVoiceQuestion({ id: Date.now(), text: spokenQuestion || reply, round: 'intake' })
      return
    }

    setVoiceQuestion(undefined)
    if (reply && result.persisted && result.checklist_ready && remainingQuestions === 0) {
      await continueResearch()
    }
  }

  const finishVoiceAnswer = async (transcript: string) => {
    if (voiceQuestion?.round === 'research') {
      await continueResearch(transcript)
      return
    }
    if (voiceQuestion?.round === 'execution') {
      setVoiceQuestion(undefined)
      setExecutionActivity('running')
      setExecutionProgress(t('settings.cyberColleague.executionRunning'))
      setChatLoading(true)
      const status = toIntakeExecutionStatus(
        await window.api.cyberColleague.request(
          'intake_execution_answer',
          { answer: transcript },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
      )
      if (!status.executionId || status.status !== 'running') {
        throw new Error(status.error || t('settings.cyberColleague.executionInterrupted'))
      }
      setExecutionId(status.executionId)
      return
    }
    const finalized = (await window.api.cyberColleague.request(
      'intake_finalize',
      undefined,
      CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
    )) as IntakeFinalizeResponse
    await completeIntakeRound(finalized || {})
  }

  useEffect(() => {
    if (!executionId) return
    let disposed = false
    let polling = false

    const poll = async () => {
      if (disposed || polling) return
      polling = true
      try {
        const status = toIntakeExecutionStatus(
          await window.api.cyberColleague.request(
            'intake_execution_status',
            undefined,
            CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
          )
        )
        if (disposed) return
        if (status.executionId && status.executionId !== executionId) return

        if (status.status === 'completed') {
          const restored = await loadOverview()
          if (disposed) return
          setOverview(status.reply ? appendAssistantReply(restored, status.reply) : restored)
          setExecutionId('')
          setExecutionActivity(undefined)
          setExecutionProgress('')
          setChatLoading(false)
        } else if (status.status === 'waiting_for_user' && status.question) {
          const restored = await loadOverview()
          if (disposed) return
          setOverview(appendAssistantReply(restored, status.question))
          setExecutionActivity(undefined)
          setExecutionProgress('')
          setChatLoading(false)
          setVoiceQuestion((current) =>
            current?.round === 'execution' && current.text === status.question
              ? current
              : { id: Date.now(), text: status.question, round: 'execution' }
          )
        } else if (status.status === 'failed') {
          setExecutionId('')
          setExecutionActivity('failed')
          setExecutionProgress('')
          setChatLoading(false)
          setError(status.error || t('settings.cyberColleague.executionInterrupted'))
        } else if (status.status === 'cancelled') {
          setExecutionId('')
          setExecutionActivity(undefined)
          setExecutionProgress('')
          setChatLoading(false)
        } else if (status.status === 'idle') {
          setExecutionId('')
          setExecutionActivity('failed')
          setExecutionProgress('')
          setChatLoading(false)
          setError(t('settings.cyberColleague.executionInterrupted'))
        } else if (status.status === 'starting' || status.status === 'running') {
          setExecutionProgress(formatExecutionProgress(status, t))
        }
      } catch (caught) {
        if (!disposed) setError(toMessage(caught))
      } finally {
        polling = false
      }
    }

    void poll()
    const timer = window.setInterval(() => void poll(), 1_000)
    return () => {
      disposed = true
      window.clearInterval(timer)
    }
  }, [executionId, loadOverview, t])

  return (
    <SettingsContentColumn theme={theme} innerClassName="max-w-6xl space-y-5 pb-8">
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="font-semibold text-xl">CyberColleague</h1>
          <div className="flex items-center gap-2 text-foreground-muted text-xs" role="status">
            <span
              className={`size-1.5 rounded-full ${ready === true ? 'bg-success' : ready === false ? 'bg-destructive' : 'bg-muted-foreground'}`}
              aria-hidden="true"
            />
            {t(`settings.cyberColleague.${ready === null ? 'checking' : ready ? 'ready' : 'unavailable'}`)}
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => void refresh()}
          loading={loading}
          aria-label={t('settings.cyberColleague.resume')}>
          <RotateCcw />
        </Button>
      </div>

      {error && (
        <Alert
          type="error"
          showIcon
          message={t('settings.cyberColleague.operationFailed')}
          description={error}
          action={
            <div className="flex flex-wrap gap-2">
              {isModelConfigurationError(error) && (
                <Button variant="outline" size="sm" onClick={() => void window.navigate({ to: '/settings/provider' })}>
                  <Settings2 />
                  {t('settings.cyberColleague.configureModel')}
                </Button>
              )}
              <Button variant="outline" size="sm" onClick={() => void refresh()} loading={loading}>
                {t('settings.cyberColleague.retry')}
              </Button>
            </div>
          }
        />
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 border-border-muted border-b pb-4">
        <SettingTitle>{t('settings.cyberColleague.videoConversation')}</SettingTitle>
        <CyberColleagueMeetingRoom
          disabled={ready !== true || chatLoading || Boolean(voiceQuestion)}
          onStart={prepareNewTaskIntake}
          onComplete={completeIntakeRound}
          onError={setError}
        />
      </div>

      <CyberColleagueSetupCard
        setup={setupStatus}
        hasActiveTask={Boolean(overview.goal.trim()) || newTaskPending}
        sampleConflictPending={isSampleConflictPending(overview)}
        sampleArtifactPath={sampleArtifactPath}
        busy={loading || chatLoading || ready !== true || Boolean(voiceQuestion)}
        onSaveSetup={saveQuickSetup}
        onLoadSample={loadSampleHandoff}
        onResolveSample={resolveSampleHandoff}
        onOpenProviders={() => void window.navigate({ to: '/settings/provider' })}
      />
      {voiceQuestion && (
        <CyberColleagueVoiceQuestion
          key={voiceQuestion.id}
          question={voiceQuestion.text}
          requestMethod={voiceQuestion.round !== 'intake' ? 'execution_answer_chunk' : 'intake_answer_chunk'}
          onAnswered={finishVoiceAnswer}
          onError={setError}
        />
      )}

      <CyberColleagueWorkbench
        snapshot={overview}
        busy={chatLoading || ready !== true || Boolean(voiceQuestion)}
        onContinue={(message) => void sendConversationMessage(message)}>
        <div className="space-y-3 border-border-muted border-t pt-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex min-w-0 items-start gap-2.5">
              <span className="mt-0.5 text-foreground-muted" aria-hidden="true">
                <MessageCircle className="size-4" />
              </span>
              <div>
                <SettingTitle>{t('settings.cyberColleague.conversationTitle')}</SettingTitle>
              </div>
            </div>
          </div>

          <ConversationThread
            turns={overview.conversation}
            streamingReply={streamingReply}
            activity={executionActivity || (chatLoading ? 'running' : undefined)}
            activityDetail={executionProgress}
            activityAction={
              chatLoading || executionActivity === 'running' ? (
                <Button variant="outline" size="sm" onClick={() => void cancelExecution()}>
                  {t('settings.cyberColleague.executionCancel')}
                </Button>
              ) : undefined
            }
            className="min-h-72"
          />
          <CyberColleaguePermissionPrompt visible={chatLoading || executionActivity === 'running'} />
          <ConversationComposer
            value={chatInput}
            onValueChange={setChatInput}
            onSend={() => void sendConversationMessage()}
            sending={chatLoading}
            disabled={ready === false || Boolean(voiceQuestion)}
            trailingAction={
              <CyberColleagueComposerVoice
                disabled={
                  ready === false || chatLoading || Boolean(voiceQuestion) || newTaskPending || !overview.goal.trim()
                }
                onError={setError}
                onTranscript={applyVoiceTranscript}
              />
            }
          />
        </div>
      </CyberColleagueWorkbench>
    </SettingsContentColumn>
  )
}

function isPong(value: unknown): boolean {
  return Boolean(value && typeof value === 'object' && 'pong' in value && value.pong === true)
}

function toOverview(value: unknown): ProjectOverview {
  return toProjectSnapshot(value)
}

function toExecutionResult(value: unknown): { reply: string } {
  if (!isRecord(value)) return { reply: '' }
  return { reply: textValue(value.reply) }
}

function toIntakeExecutionStatus(value: unknown): IntakeExecutionStatus {
  if (!isRecord(value))
    return {
      executionId: '',
      status: 'idle',
      reply: '',
      error: '',
      question: '',
      questionId: '',
      cycle: 0,
      currentAction: ''
    }
  const rawStatus = textValue(value.status)
  const status = ['idle', 'starting', 'running', 'waiting_for_user', 'completed', 'failed', 'cancelled'].includes(
    rawStatus
  )
    ? (rawStatus as IntakeExecutionStatus['status'])
    : 'idle'
  return {
    executionId: textValue(value.execution_id),
    status,
    reply: textValue(value.reply),
    error: textValue(value.error),
    question: textValue(value.question),
    questionId: textValue(value.question_id),
    cycle: typeof value.cycle === 'number' && Number.isFinite(value.cycle) ? Math.max(0, Math.floor(value.cycle)) : 0,
    currentAction: textValue(value.current_action)
  }
}

function formatExecutionProgress(status: IntakeExecutionStatus, t: TFunction): string {
  const action = (() => {
    switch (status.currentAction) {
      case 'observe_context':
        return t('settings.cyberColleague.executionReadingContext')
      case 'study_material':
        return t('settings.cyberColleague.executionStudyingMaterial')
      case 'plan_task':
        return t('settings.cyberColleague.executionPlanning')
      case 'execute_step':
      case 'continue_execution':
        return t('settings.cyberColleague.executionWorkingStep')
      case 'verify_result':
        return t('settings.cyberColleague.executionVerifying')
      case 'deliver_result':
        return t('settings.cyberColleague.executionPreparingDelivery')
      case 'review_with_user':
        return t('settings.cyberColleague.executionReviewing')
      default:
        return t('settings.cyberColleague.executionRunning')
    }
  })()
  return status.cycle > 0
    ? t('settings.cyberColleague.executionCycleProgress', { cycle: status.cycle, action })
    : action
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function textValue(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function appendAssistantReply(overview: ProjectOverview, reply: string): ProjectOverview {
  const normalized = reply.trim()
  if (!normalized) return overview
  const last = overview.conversation.at(-1)
  if (last?.role === 'assistant' && last.content.trim() === normalized) return overview
  return {
    ...overview,
    conversation: [...overview.conversation, { role: 'assistant', content: normalized }]
  }
}

function toMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error)
  return message.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, '')
}

function isModelConfigurationError(message: string): boolean {
  return /模型服务|可用于自动执行的模型|专用执行模型|model.+(?:available|configured|enabled)/i.test(message)
}

function isSampleConflictPending(overview: ProjectOverview): boolean {
  if (overview.phase !== 'deep_research' || overview.questions.length === 0) return false
  return overview.materials.some((item) => item.title === 'q4_launch_plan.md' || item.title === 'vendor_quote_sheet.csv')
}

export default CyberColleagueSettings
