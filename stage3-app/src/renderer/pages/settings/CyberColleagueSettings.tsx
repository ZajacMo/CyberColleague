import { Alert, Badge, Button, Textarea } from '@cherrystudio/ui'
import { useTheme } from '@renderer/context/ThemeProvider'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import {
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Circle,
  FilePlus2,
  FileText,
  MessageCircle,
  PencilLine,
  Play,
  Plus,
  RotateCcw,
  Search,
  Send,
  Settings2,
  TriangleAlert,
  Video,
  Workflow
} from 'lucide-react'
import { type FC, useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SettingGroup, SettingsContentColumn, SettingTitle } from '.'
import { ConversationComposer, ConversationThread, type ConversationTurn } from './CyberColleagueConversation'
import { CyberColleagueMeetingRoom } from './CyberColleagueMeetingRoom'

const PHASES = ['quick_intake', 'deep_research', 'execution'] as const
const PHASE_KEYS: Record<string, string> = {
  quick_intake: 'settings.cyberColleague.phaseNames.quick_intake',
  deep_research: 'settings.cyberColleague.phaseNames.deep_research',
  execution: 'settings.cyberColleague.phaseNames.execution'
}
const NEXT_ACTION_KEYS: Record<string, string> = {
  quick_intake: 'settings.cyberColleague.nextActions.quick_intake',
  deep_research: 'settings.cyberColleague.nextActions.deep_research',
  execution: 'settings.cyberColleague.nextActions.execution'
}
const STATUS_KEYS: Record<string, string> = {
  ACTING: 'settings.cyberColleague.status.ACTING',
  DELIVERED: 'settings.cyberColleague.status.DELIVERED',
  DONE: 'settings.cyberColleague.status.DONE',
  NEEDS_CLARIFICATION: 'settings.cyberColleague.status.NEEDS_CLARIFICATION',
  NEEDS_REVIEW: 'settings.cyberColleague.status.NEEDS_REVIEW',
  NEW: 'settings.cyberColleague.status.NEW',
  READY_TO_ACT: 'settings.cyberColleague.status.READY_TO_ACT',
  UNDERSTANDING: 'settings.cyberColleague.status.UNDERSTANDING',
  VERIFYING: 'settings.cyberColleague.status.VERIFYING',
  WAITING_FOR_USER: 'settings.cyberColleague.status.WAITING_FOR_USER'
}
const SLOT_KEYS: Record<string, string> = {
  goal: 'settings.cyberColleague.slots.goal',
  current_state: 'settings.cyberColleague.slots.current_state',
  constraint: 'settings.cyberColleague.slots.constraint',
  problem: 'settings.cyberColleague.slots.problem',
  background: 'settings.cyberColleague.slots.background',
  reference: 'settings.cyberColleague.slots.reference'
}
const SLOT_QUESTION_KEYS: Record<string, string> = {
  goal: 'settings.cyberColleague.slotQuestions.goal',
  current_state: 'settings.cyberColleague.slotQuestions.current_state',
  constraint: 'settings.cyberColleague.slotQuestions.constraint',
  problem: 'settings.cyberColleague.slotQuestions.problem',
  background: 'settings.cyberColleague.slotQuestions.background',
  reference: 'settings.cyberColleague.slotQuestions.reference'
}
const SOURCE_KEYS: Record<string, string> = {
  code: 'settings.cyberColleague.sources.code',
  dataset: 'settings.cyberColleague.sources.dataset',
  document: 'settings.cyberColleague.sources.document',
  file: 'settings.cyberColleague.sources.file',
  image: 'settings.cyberColleague.sources.image',
  pdf: 'settings.cyberColleague.sources.pdf',
  presentation: 'settings.cyberColleague.sources.presentation',
  screen: 'settings.cyberColleague.sources.screen',
  spreadsheet: 'settings.cyberColleague.sources.spreadsheet',
  webpage: 'settings.cyberColleague.sources.webpage'
}

type ChecklistSlot = {
  key: string
  description: string
  status: 'empty' | 'filled'
  value: string
}

type Material = {
  id: string
  title: string
  source: string
  role: string
  uri_or_path: string
  depth: string
  pinned: boolean
  read_status: 'pending' | 'studied' | 'failed'
  read_note: string
}

type ResearchFinding = {
  item_id: string
  title: string
  summary: string
  source: string
  uri_or_path: string
  read_ok: boolean
  read_note: string
  evidence_excerpt: string
  analysis_ok: boolean
}

type ProjectOverview = {
  session_id: string
  goal: string
  current_phase: string
  task_status: string
  pending_steps: string[]
  completed_steps: string[]
  checklist: { goal: string; slots: ChecklistSlot[]; summaries: string[] } | null
  progress: { filled: number; total: number }
  missing_questions: string[]
  deep_questions: string[]
  materials: Material[]
  research_findings: ResearchFinding[]
  conversation: ConversationTurn[]
}

const EMPTY_OVERVIEW: ProjectOverview = {
  session_id: '',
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

const CyberColleagueSettings: FC = () => {
  const { t } = useTranslation()
  const { theme } = useTheme()
  const [goal, setGoal] = useState('')
  const [overview, setOverview] = useState<ProjectOverview>(EMPTY_OVERVIEW)
  const [ready, setReady] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(false)
  const [latestResult, setLatestResult] = useState('')
  const [error, setError] = useState('')
  const [selectedSlotKey, setSelectedSlotKey] = useState('')
  const [slotAnswer, setSlotAnswer] = useState('')
  const [selectedDeepQuestion, setSelectedDeepQuestion] = useState('')
  const [researchAnswer, setResearchAnswer] = useState('')
  const [showNewTask, setShowNewTask] = useState(false)
  const [expandedFindingIds, setExpandedFindingIds] = useState<string[]>([])
  const [chatInput, setChatInput] = useState('')
  const [streamingReply, setStreamingReply] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [meetingOpen, setMeetingOpen] = useState(false)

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
      const [ping, restored] = await Promise.all([
        window.api.cyberColleague.request('ping', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY),
        window.api.cyberColleague.request('project_overview', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      ])
      setReady(isPong(ping))
      setOverview(toOverview(restored))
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

  const missingSlots = useMemo(
    () => overview.checklist?.slots.filter((slot) => slot.status === 'empty') || [],
    [overview.checklist]
  )

  useEffect(() => {
    const slots = overview.checklist?.slots || []
    if (!slots.some((slot) => slot.key === selectedSlotKey)) {
      setSelectedSlotKey(missingSlots[0]?.key || '')
      setSlotAnswer('')
    }
  }, [missingSlots, overview.checklist?.slots, selectedSlotKey])

  useEffect(() => {
    if (!overview.deep_questions.includes(selectedDeepQuestion)) {
      setSelectedDeepQuestion(overview.deep_questions[0] || '')
      setResearchAnswer('')
    }
  }, [overview.deep_questions, selectedDeepQuestion])

  const startTask = async () => {
    const nextGoal = goal.trim()
    if (!nextGoal) return
    setLoading(true)
    setError('')
    try {
      await window.api.cyberColleague.request('brain_start', { goal: nextGoal }, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      await loadOverview()
      setReady(true)
      setGoal('')
      setLatestResult('')
      setShowNewTask(false)
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const runPhase = async (message: string) => {
    setLoading(true)
    setError('')
    try {
      const result = toExecutionResult(await window.api.cyberColleague.execute(message))
      if (result.reply) setLatestResult(result.reply)
      await loadOverview()
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const sendConversationMessage = async (messageOverride?: string) => {
    const message = (messageOverride ?? chatInput).trim()
    if (!message || chatLoading) return

    const startingTurns = overview.conversation
    const optimisticTurns: ConversationTurn[] = [...startingTurns, { role: 'user', content: message }]
    setOverview((current) => ({ ...current, conversation: optimisticTurns }))
    setChatInput('')
    setStreamingReply('')
    setChatLoading(true)
    setError('')

    let streamed = ''
    try {
      if (!overview.goal) {
        await window.api.cyberColleague.request('brain_start', { goal: message }, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      }
      const result = toExecutionResult(
        await window.api.cyberColleague.streamChat(
          message,
          (chunk) => {
            streamed += chunk
            setStreamingReply(streamed)
          },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
      )
      const reply = result.reply || streamed
      const fallbackTurns: ConversationTurn[] = reply
        ? [...optimisticTurns, { role: 'assistant', content: reply }]
        : optimisticTurns
      const restored = await loadOverview()
      if (restored.conversation.length < fallbackTurns.length) {
        setOverview({ ...restored, conversation: fallbackTurns })
      }
      setReady(true)
    } catch (caught) {
      setOverview((current) => ({ ...current, conversation: startingTurns }))
      setChatInput(message)
      setError(toMessage(caught))
    } finally {
      setStreamingReply('')
      setChatLoading(false)
    }
  }

  const beginDeepResearch = async () => {
    setLoading(true)
    setError('')
    try {
      await window.api.cyberColleague.request(
        'brain_phase',
        { phase: 'deep_research' },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      const result = toExecutionResult(
        await window.api.cyberColleague.execute(
          '现在只推进“深入研究”阶段。第一步必须调用赛博同事的材料精读工具，阅读全部待处理材料；然后核对关键事实、证据、约束和风险，把可追溯结论与待确认问题写回共享项目大脑。不要开始执行项目。'
        )
      )
      if (result.reply) setLatestResult(result.reply)
      await loadOverview()
    } catch (caught) {
      await loadOverview().catch(() => undefined)
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const saveSlotAnswer = async () => {
    const text = slotAnswer.trim()
    if (!selectedSlotKey || !text) return
    setLoading(true)
    setError('')
    try {
      const next = await window.api.cyberColleague.request(
        'answer_checklist',
        { slot_key: selectedSlotKey, text },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      const nextOverview = toOverview(next)
      setOverview(nextOverview)
      setSelectedSlotKey(nextOverview.checklist?.slots.find((slot) => slot.status === 'empty')?.key || '')
      setSlotAnswer('')
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const saveResearchAnswer = async () => {
    const text = researchAnswer.trim()
    if (!selectedDeepQuestion || !text) return
    setLoading(true)
    setError('')
    try {
      const next = await window.api.cyberColleague.request(
        'answer_deep_question',
        { question: selectedDeepQuestion, text },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      setOverview(toOverview(next))
      setResearchAnswer('')
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const attachMaterials = async () => {
    setError('')
    const files = await window.api.file.select({ properties: ['openFile', 'multiSelections'] })
    if (!files?.length) return
    setLoading(true)
    try {
      for (const file of files) {
        await window.api.cyberColleague.request(
          'observe_context',
          {
            title: file.origin_name || file.name,
            uri_or_path: file.path,
            content: t('settings.cyberColleague.materialAddedByUser'),
            role: 'reference',
            pinned: true
          },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
      }
      await loadOverview()
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const selectSlot = (slot: ChecklistSlot) => {
    setSelectedSlotKey(slot.key)
    setSlotAnswer(slot.status === 'filled' ? slot.value : '')
  }

  const toggleFindingEvidence = (findingId: string) => {
    setExpandedFindingIds((current) =>
      current.includes(findingId) ? current.filter((id) => id !== findingId) : [...current, findingId]
    )
  }

  const selectedSlot = overview.checklist?.slots.find((slot) => slot.key === selectedSlotKey)
  const selectedSlotIndex = missingSlots.findIndex((slot) => slot.key === selectedSlotKey)
  const selectedSlotQuestion =
    (selectedSlot ? t(SLOT_QUESTION_KEYS[selectedSlot.key] || '') : '') ||
    overview.missing_questions[selectedSlotIndex] ||
    selectedSlot?.description ||
    t('settings.cyberColleague.addDetails')
  const nextAction =
    overview.pending_steps[0] || t(NEXT_ACTION_KEYS[overview.current_phase] || NEXT_ACTION_KEYS.quick_intake)
  const phaseActionMessage =
    overview.current_phase === 'quick_intake'
      ? '现在只推进“快速了解”阶段：整理已知信息和材料，识别真正缺失的关键内容，把理解写回共享项目大脑。不要开始执行项目。'
      : overview.current_phase === 'deep_research'
        ? '继续深入研究当前项目：阅读材料、交叉核对事实与风险，把新的结论和问题写回共享项目大脑。不要开始执行项目。'
        : '继续推进当前任务，并在交付前完成结果验证。'

  return (
    <SettingsContentColumn theme={theme} innerClassName="max-w-5xl space-y-5 pb-8">
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <SettingTitle>{t('settings.cyberColleague.title')}</SettingTitle>
          <p className="text-foreground-muted text-sm leading-6">{t('settings.cyberColleague.description')}</p>
          <div className="flex items-start gap-2 pt-1 text-foreground-muted text-xs leading-5">
            <Workflow className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{t('settings.cyberColleague.orchestrationDescription')}</span>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <Button variant="outline" size="sm" onClick={() => setMeetingOpen(true)} disabled={meetingOpen}>
            <Video />
            {t('settings.cyberColleague.startVideoMeeting')}
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => void refresh()}
            loading={loading}
            aria-label={t('settings.cyberColleague.resume')}>
            <RotateCcw />
          </Button>
        </div>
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

      <div className="flex items-center gap-2 text-foreground-muted text-xs" role="status">
        <span
          className={`size-2 rounded-full ${ready === true ? 'bg-success' : ready === false ? 'bg-destructive' : 'bg-muted-foreground'}`}
          aria-hidden="true"
        />
        {ready === null
          ? t('settings.cyberColleague.checking')
          : ready
            ? t('settings.cyberColleague.ready')
            : t('settings.cyberColleague.unavailable')}
      </div>

      {meetingOpen ? (
        <CyberColleagueMeetingRoom
          turns={overview.conversation}
          streamingReply={streamingReply}
          input={chatInput}
          onInputChange={setChatInput}
          onSend={(message) => void sendConversationMessage(message)}
          sending={chatLoading}
          onClose={() => setMeetingOpen(false)}
        />
      ) : (
        <SettingGroup theme={theme} className="space-y-3">
          <SectionHeading
            icon={<MessageCircle />}
            title={t('settings.cyberColleague.conversationTitle')}
            description={t('settings.cyberColleague.conversationDescription')}
            action={
              <Button variant="outline" size="sm" onClick={() => setMeetingOpen(true)}>
                <Video />
                {t('settings.cyberColleague.startVideoMeeting')}
              </Button>
            }
          />
          <ConversationThread turns={overview.conversation} streamingReply={streamingReply} />
          <ConversationComposer
            value={chatInput}
            onValueChange={setChatInput}
            onSend={() => void sendConversationMessage()}
            sending={chatLoading}
            disabled={ready === false}
          />
        </SettingGroup>
      )}

      {!overview.goal ? (
        <SettingGroup theme={theme} className="space-y-3">
          <div>
            <SettingTitle>{t('settings.cyberColleague.newTask')}</SettingTitle>
            <p className="mt-1 text-foreground-muted text-xs leading-5">{t('settings.cyberColleague.goalHint')}</p>
          </div>
          <Textarea.Input
            aria-label={t('settings.cyberColleague.goalLabel')}
            value={goal}
            onValueChange={setGoal}
            placeholder={t('settings.cyberColleague.goalPlaceholder')}
            className="min-h-28 resize-none text-sm"
            maxLength={2000}
          />
          <Button onClick={() => void startTask()} disabled={!goal.trim()} loading={loading}>
            <Play />
            {t('settings.cyberColleague.start')}
          </Button>
        </SettingGroup>
      ) : (
        <>
          <SettingGroup theme={theme} className="space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <div className="text-foreground-muted text-xs">{t('settings.cyberColleague.currentTask')}</div>
                <h2 className="mt-1 break-words font-semibold text-base text-foreground leading-6">{overview.goal}</h2>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Badge variant="outline">{t(STATUS_KEYS[overview.task_status] || STATUS_KEYS.NEW)}</Badge>
                <Button variant="ghost" size="sm" onClick={() => setShowNewTask((visible) => !visible)}>
                  <Plus />
                  {t('settings.cyberColleague.newTask')}
                </Button>
              </div>
            </div>
            <PhaseTracker currentPhase={overview.current_phase} />
            <div className="grid gap-3 text-sm sm:grid-cols-2">
              <StatusItem label={t('settings.cyberColleague.nextAction')} value={nextAction} />
              <StatusItem
                label={t('settings.cyberColleague.progress')}
                value={t('settings.cyberColleague.progressValue', {
                  completed: overview.completed_steps.length,
                  pending: overview.pending_steps.length
                })}
              />
            </div>
            {showNewTask && (
              <div className="space-y-3 border-border/60 border-t pt-4">
                <div>
                  <div className="font-medium text-foreground text-sm">{t('settings.cyberColleague.newTask')}</div>
                  <p className="mt-1 text-foreground-muted text-xs leading-5">
                    {t('settings.cyberColleague.replaceTaskHint')}
                  </p>
                </div>
                <Textarea.Input
                  aria-label={t('settings.cyberColleague.goalLabel')}
                  value={goal}
                  onValueChange={setGoal}
                  placeholder={t('settings.cyberColleague.goalPlaceholder')}
                  className="min-h-24 resize-none text-sm"
                  maxLength={2000}
                />
                <div className="flex gap-2">
                  <Button onClick={() => void startTask()} disabled={!goal.trim()} loading={loading}>
                    <Play />
                    {t('settings.cyberColleague.replaceTask')}
                  </Button>
                  <Button variant="ghost" onClick={() => setShowNewTask(false)}>
                    {t('common.cancel')}
                  </Button>
                </div>
              </div>
            )}
          </SettingGroup>

          <SettingGroup theme={theme} className="space-y-4">
            <SectionHeading
              icon={<Search />}
              title={t('settings.cyberColleague.intakeTitle')}
              description={t('settings.cyberColleague.intakeDescription')}
              aside={t('settings.cyberColleague.understoodProgress', overview.progress)}
            />
            <div className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
              <div
                className="h-full rounded-full bg-primary transition-[width]"
                style={{ width: `${checklistPercent(overview.progress)}%` }}
              />
            </div>
            <ul className="divide-y divide-border-muted rounded-xl border border-border">
              {(overview.checklist?.slots || []).map((slot) => (
                <li key={slot.key} className="flex items-start gap-3 px-3 py-3">
                  {slot.status === 'filled' ? (
                    <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
                  ) : (
                    <Circle className="mt-0.5 size-4 shrink-0 text-foreground-muted" aria-hidden="true" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="font-medium text-foreground text-sm">{slotLabel(t, slot)}</div>
                    <p className="mt-1 break-words text-foreground-muted text-xs leading-5">
                      {slot.status === 'filled' ? slot.value : t('settings.cyberColleague.notYetKnown')}
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => selectSlot(slot)}
                    aria-pressed={selectedSlotKey === slot.key}>
                    {slot.status === 'filled' && <PencilLine />}
                    {t(
                      slot.status === 'filled'
                        ? 'settings.cyberColleague.correctThis'
                        : 'settings.cyberColleague.answerThis'
                    )}
                  </Button>
                </li>
              ))}
            </ul>

            {selectedSlot && (
              <div className="space-y-3 rounded-xl bg-background-subtle p-3">
                <div>
                  <div className="font-medium text-foreground text-sm">{selectedSlotQuestion}</div>
                  <p className="mt-1 text-foreground-muted text-xs">
                    {t(
                      selectedSlot.status === 'filled'
                        ? 'settings.cyberColleague.correctionHint'
                        : 'settings.cyberColleague.answerHint'
                    )}
                  </p>
                </div>
                <Textarea.Input
                  aria-label={t('settings.cyberColleague.slotAnswerLabel')}
                  value={slotAnswer}
                  onValueChange={setSlotAnswer}
                  placeholder={t('settings.cyberColleague.slotAnswerPlaceholder')}
                  className="min-h-20 resize-none text-sm"
                  maxLength={4000}
                />
                <Button size="sm" onClick={() => void saveSlotAnswer()} disabled={!slotAnswer.trim()} loading={loading}>
                  {selectedSlot.status === 'filled' ? <PencilLine /> : <Send />}
                  {t(
                    selectedSlot.status === 'filled'
                      ? 'settings.cyberColleague.saveCorrection'
                      : 'settings.cyberColleague.saveAnswer'
                  )}
                </Button>
              </div>
            )}

            {missingSlots.length === 0 && (
              <div className="flex items-center gap-2 text-sm text-success">
                <Check className="size-4" aria-hidden="true" />
                {t('settings.cyberColleague.intakeComplete')}
              </div>
            )}
          </SettingGroup>

          <SettingGroup theme={theme} className="space-y-3">
            <SectionHeading
              icon={<FileText />}
              title={t('settings.cyberColleague.materialsTitle')}
              description={t('settings.cyberColleague.materialsDescription')}
              action={
                <Button variant="outline" size="sm" onClick={() => void attachMaterials()} loading={loading}>
                  <FilePlus2 />
                  {t('settings.cyberColleague.addMaterial')}
                </Button>
              }
            />
            {overview.materials.length > 0 ? (
              <ul className="divide-y divide-border-muted rounded-xl border border-border">
                {overview.materials.map((material) => (
                  <li key={material.id} className="flex items-start gap-3 px-3 py-3">
                    {material.read_status === 'failed' ? (
                      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
                    ) : (
                      <FileText className="mt-0.5 size-4 shrink-0 text-foreground-muted" aria-hidden="true" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium text-foreground text-sm">{material.title}</div>
                      <div className="mt-1 truncate text-foreground-muted text-xs">
                        {material.uri_or_path ||
                          t(SOURCE_KEYS[material.source] || 'settings.cyberColleague.sources.file')}
                      </div>
                      {material.read_status === 'failed' && (
                        <p className="mt-1 text-warning text-xs leading-5">
                          {material.read_note || t('settings.cyberColleague.materialReadFailedHint')}
                        </p>
                      )}
                    </div>
                    <Badge variant="outline" className="shrink-0">
                      {t(
                        material.read_status === 'studied'
                          ? 'settings.cyberColleague.materialStudied'
                          : material.read_status === 'failed'
                            ? 'settings.cyberColleague.materialReadFailed'
                            : 'settings.cyberColleague.materialPending'
                      )}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyLine text={t('settings.cyberColleague.noMaterials')} />
            )}
          </SettingGroup>

          <SettingGroup theme={theme} className="space-y-4">
            <SectionHeading
              icon={<BookOpen />}
              title={t('settings.cyberColleague.researchTitle')}
              description={t('settings.cyberColleague.researchDescription')}
              aside={t('settings.cyberColleague.findingCount', { count: overview.research_findings.length })}
            />

            {overview.research_findings.length > 0 ? (
              <ul className="space-y-4">
                {overview.research_findings.map((finding) => {
                  const evidenceExpanded = expandedFindingIds.includes(finding.item_id)
                  return (
                    <li key={finding.item_id} className="space-y-3 rounded-xl border border-border p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="truncate font-medium text-foreground text-sm">{finding.title}</div>
                          {finding.uri_or_path && (
                            <div className="mt-1 truncate text-foreground-muted text-xs">{finding.uri_or_path}</div>
                          )}
                        </div>
                        <Badge variant="outline" className="shrink-0">
                          {t(
                            !finding.read_ok
                              ? 'settings.cyberColleague.findingReadFailed'
                              : finding.analysis_ok
                                ? 'settings.cyberColleague.findingAnalyzed'
                                : 'settings.cyberColleague.findingAnalysisPending'
                          )}
                        </Badge>
                      </div>

                      {finding.read_ok ? (
                        <p className="whitespace-pre-wrap text-foreground-muted text-sm leading-6">{finding.summary}</p>
                      ) : (
                        <div className="flex items-start gap-2 rounded-lg bg-warning-bg px-3 py-2 text-warning-text text-xs leading-5">
                          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                          <span>{finding.read_note || t('settings.cyberColleague.findingReadFailedDescription')}</span>
                        </div>
                      )}

                      {finding.evidence_excerpt && (
                        <div>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => toggleFindingEvidence(finding.item_id)}
                            aria-expanded={evidenceExpanded}>
                            {evidenceExpanded ? <ChevronUp /> : <ChevronDown />}
                            {t(
                              evidenceExpanded
                                ? 'settings.cyberColleague.hideEvidence'
                                : 'settings.cyberColleague.showEvidence'
                            )}
                          </Button>
                          {evidenceExpanded && (
                            <div className="mt-2 rounded-lg border border-border-muted bg-background-subtle p-3">
                              <div className="font-medium text-foreground text-xs">
                                {t('settings.cyberColleague.evidenceExcerpt')}
                              </div>
                              <p className="mt-1 whitespace-pre-wrap text-foreground-muted text-xs leading-5">
                                {finding.evidence_excerpt}
                              </p>
                            </div>
                          )}
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            ) : (
              <EmptyLine text={t('settings.cyberColleague.noFindings')} />
            )}

            {overview.deep_questions.length > 0 && (
              <div className="space-y-3 border-border/60 border-t pt-4">
                <div className="font-medium text-foreground text-sm">
                  {t('settings.cyberColleague.researchQuestions')}
                </div>
                <div className="flex flex-wrap gap-2">
                  {overview.deep_questions.map((question) => (
                    <Button
                      key={question}
                      variant={selectedDeepQuestion === question ? 'outline' : 'ghost'}
                      size="sm"
                      onClick={() => setSelectedDeepQuestion(question)}
                      aria-pressed={selectedDeepQuestion === question}>
                      {question}
                    </Button>
                  ))}
                </div>
                <Textarea.Input
                  aria-label={t('settings.cyberColleague.researchAnswerLabel')}
                  value={researchAnswer}
                  onValueChange={setResearchAnswer}
                  placeholder={t('settings.cyberColleague.researchAnswerPlaceholder')}
                  className="min-h-20 resize-none text-sm"
                  maxLength={4000}
                />
                <Button
                  size="sm"
                  onClick={() => void saveResearchAnswer()}
                  disabled={!selectedDeepQuestion || !researchAnswer.trim()}
                  loading={loading}>
                  <Send />
                  {t('settings.cyberColleague.saveAnswer')}
                </Button>
              </div>
            )}

            <div className="flex flex-wrap gap-2 border-border/60 border-t pt-4">
              {overview.current_phase === 'quick_intake' ? (
                <Button onClick={() => void beginDeepResearch()} loading={loading}>
                  <BookOpen />
                  {t('settings.cyberColleague.beginResearch')}
                </Button>
              ) : (
                <Button onClick={() => void runPhase(phaseActionMessage)} loading={loading}>
                  <Play />
                  {t(
                    overview.current_phase === 'deep_research'
                      ? 'settings.cyberColleague.continueResearch'
                      : 'settings.cyberColleague.continueAutomatically'
                  )}
                </Button>
              )}
              {overview.current_phase === 'quick_intake' && (
                <Button variant="outline" onClick={() => void runPhase(phaseActionMessage)} loading={loading}>
                  <Search />
                  {t('settings.cyberColleague.organizeUnderstanding')}
                </Button>
              )}
            </div>
          </SettingGroup>

          {latestResult && (
            <SettingGroup theme={theme} className="space-y-2">
              <SettingTitle>{t('settings.cyberColleague.latestResult')}</SettingTitle>
              <p className="whitespace-pre-wrap rounded-xl bg-background-subtle p-4 text-foreground text-sm leading-6">
                {latestResult}
              </p>
            </SettingGroup>
          )}
        </>
      )}
    </SettingsContentColumn>
  )
}

function PhaseTracker({ currentPhase }: { currentPhase: string }) {
  const { t } = useTranslation()
  const currentIndex = Math.max(0, PHASES.indexOf(currentPhase as (typeof PHASES)[number]))
  return (
    <ol className="grid grid-cols-3 gap-2" aria-label={t('settings.cyberColleague.phaseProgress')}>
      {PHASES.map((phase, index) => {
        const complete = index < currentIndex
        const active = index === currentIndex
        return (
          <li
            key={phase}
            className={`flex items-center gap-2 rounded-lg px-2 py-2 text-xs ${
              active ? 'bg-primary text-primary-foreground' : 'bg-background-subtle text-foreground-muted'
            }`}
            aria-current={active ? 'step' : undefined}>
            <span
              className={`flex size-5 shrink-0 items-center justify-center rounded-full border ${
                complete
                  ? 'border-success bg-success text-white'
                  : active
                    ? 'border-primary-foreground/60'
                    : 'border-border'
              }`}>
              {complete ? <Check className="size-3" aria-hidden="true" /> : index + 1}
            </span>
            <span className="truncate">{t(PHASE_KEYS[phase])}</span>
          </li>
        )
      })}
    </ol>
  )
}

function SectionHeading({
  icon,
  title,
  description,
  aside,
  action
}: {
  icon: React.ReactElement
  title: string
  description: string
  aside?: string
  action?: React.ReactNode
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="flex min-w-0 items-start gap-2.5">
        <span className="mt-0.5 text-foreground-muted [&_svg]:size-4" aria-hidden="true">
          {icon}
        </span>
        <div>
          <SettingTitle>{title}</SettingTitle>
          <p className="mt-1 text-foreground-muted text-xs leading-5">{description}</p>
        </div>
      </div>
      {action || (aside ? <span className="shrink-0 text-foreground-muted text-xs">{aside}</span> : null)}
    </div>
  )
}

function StatusItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <div className="text-foreground-muted text-xs">{label}</div>
      <div className="mt-1 break-words text-foreground text-sm">{value}</div>
    </div>
  )
}

function EmptyLine({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 rounded-xl border border-border/70 border-dashed px-3 py-4 text-foreground-muted text-sm">
      <Circle className="size-4 shrink-0" aria-hidden="true" />
      {text}
    </div>
  )
}

function isPong(value: unknown): boolean {
  return Boolean(value && typeof value === 'object' && 'pong' in value && value.pong === true)
}

function toOverview(value: unknown): ProjectOverview {
  if (!value || typeof value !== 'object') return EMPTY_OVERVIEW
  const record = value as Record<string, unknown>
  const rawChecklist = isRecord(record.checklist) ? record.checklist : null
  const rawProgress = isRecord(record.progress) ? record.progress : null
  return {
    session_id: textValue(record.session_id),
    goal: textValue(record.goal),
    current_phase: textValue(record.current_phase) || 'quick_intake',
    task_status: textValue(record.task_status) || 'NEW',
    pending_steps: stringList(record.pending_steps),
    completed_steps: stringList(record.completed_steps),
    checklist: rawChecklist
      ? {
          goal: textValue(rawChecklist.goal),
          slots: Array.isArray(rawChecklist.slots)
            ? rawChecklist.slots
                .filter(isRecord)
                .map(toChecklistSlot)
                .filter((slot) => slot.key)
            : [],
          summaries: stringList(rawChecklist.summaries)
        }
      : null,
    progress: {
      filled: numberValue(rawProgress?.filled),
      total: numberValue(rawProgress?.total)
    },
    missing_questions: stringList(record.missing_questions),
    deep_questions: stringList(record.deep_questions),
    materials: Array.isArray(record.materials) ? record.materials.filter(isRecord).map(toMaterial) : [],
    research_findings: Array.isArray(record.research_findings)
      ? record.research_findings.filter(isRecord).map(toResearchFinding)
      : [],
    conversation: Array.isArray(record.conversation)
      ? record.conversation
          .filter(isRecord)
          .map(toConversationTurn)
          .filter((turn) => turn.content)
      : []
  }
}

function toConversationTurn(record: Record<string, unknown>): ConversationTurn {
  return {
    role: record.role === 'user' ? 'user' : 'assistant',
    content: textValue(record.content)
  }
}

function toChecklistSlot(record: Record<string, unknown>): ChecklistSlot {
  return {
    key: textValue(record.key),
    description: textValue(record.description),
    status: record.status === 'filled' ? 'filled' : 'empty',
    value: textValue(record.value)
  }
}

function toMaterial(record: Record<string, unknown>): Material {
  const depth = textValue(record.depth)
  const rawReadStatus = textValue(record.read_status)
  const readStatus =
    rawReadStatus === 'failed' || rawReadStatus === 'studied'
      ? rawReadStatus
      : depth === 'studied'
        ? 'studied'
        : 'pending'
  return {
    id: textValue(record.id),
    title: textValue(record.title),
    source: textValue(record.source),
    role: textValue(record.role),
    uri_or_path: textValue(record.uri_or_path),
    depth,
    pinned: record.pinned === true,
    read_status: readStatus,
    read_note: textValue(record.read_note)
  }
}

function toResearchFinding(record: Record<string, unknown>): ResearchFinding {
  return {
    item_id: textValue(record.item_id),
    title: textValue(record.title),
    summary: textValue(record.summary),
    source: textValue(record.source),
    uri_or_path: textValue(record.uri_or_path),
    read_ok: record.read_ok === true,
    read_note: textValue(record.read_note),
    evidence_excerpt: textValue(record.evidence_excerpt),
    analysis_ok: record.analysis_ok !== false
  }
}

function toExecutionResult(value: unknown): { reply: string } {
  if (!isRecord(value)) return { reply: '' }
  return { reply: textValue(value.reply) }
}

function slotLabel(t: (key: string) => string, slot: ChecklistSlot): string {
  const key = SLOT_KEYS[slot.key]
  return key ? t(key) : slot.description
}

function checklistPercent(progress: { filled: number; total: number }): number {
  if (progress.total <= 0) return 0
  return Math.min(100, Math.round((progress.filled / progress.total) * 100))
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function textValue(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function numberValue(value: unknown): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []
}

function toMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error)
  return message.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, '')
}

function isModelConfigurationError(message: string): boolean {
  return /模型服务|可用于自动执行的模型|model.+(?:available|configured|enabled)/i.test(message)
}

export default CyberColleagueSettings
