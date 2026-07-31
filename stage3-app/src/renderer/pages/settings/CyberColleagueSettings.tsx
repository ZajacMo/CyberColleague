import { Alert, Badge, Button, Textarea } from '@cherrystudio/ui'
import { useTheme } from '@renderer/context/ThemeProvider'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { CheckCircle2, CircleDot, Play, RotateCcw, Workflow } from 'lucide-react'
import { type FC, useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { SettingGroup, SettingsContentColumn, SettingTitle } from '.'

const NEXT_ACTION_KEYS: Record<string, string> = {
  quick_intake: 'settings.cyberColleague.nextActions.quick_intake',
  deep_research: 'settings.cyberColleague.nextActions.deep_research',
  execution: 'settings.cyberColleague.nextActions.execution'
}
const PHASE_KEYS: Record<string, string> = {
  quick_intake: 'settings.cyberColleague.phaseNames.quick_intake',
  deep_research: 'settings.cyberColleague.phaseNames.deep_research',
  execution: 'settings.cyberColleague.phaseNames.execution'
}
const STATUS_KEYS: Record<string, string> = {
  ACTING: 'settings.cyberColleague.status.ACTING',
  DELIVERED: 'settings.cyberColleague.status.DELIVERED',
  DONE: 'settings.cyberColleague.status.DONE',
  NEEDS_REVIEW: 'settings.cyberColleague.status.NEEDS_REVIEW',
  NEW: 'settings.cyberColleague.status.NEW',
  READY_TO_ACT: 'settings.cyberColleague.status.READY_TO_ACT',
  VERIFYING: 'settings.cyberColleague.status.VERIFYING',
  WAITING_FOR_USER: 'settings.cyberColleague.status.WAITING_FOR_USER'
}

type BrainHandoff = {
  session_id: string
  goal: string
  current_phase: string
  task_status: string
  pending_steps: string[]
  completed_steps: string[]
}

const EMPTY_HANDOFF: BrainHandoff = {
  session_id: '',
  goal: '',
  current_phase: 'quick_intake',
  task_status: 'NEW',
  pending_steps: [],
  completed_steps: []
}

const CyberColleagueSettings: FC = () => {
  const { t } = useTranslation()
  const { theme } = useTheme()
  const [goal, setGoal] = useState('')
  const [handoff, setHandoff] = useState<BrainHandoff>(EMPTY_HANDOFF)
  const [ready, setReady] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(false)
  const [latestResult, setLatestResult] = useState('')
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [ping, restored] = await Promise.all([
        window.api.cyberColleague.request('ping', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY),
        window.api.cyberColleague.request('brain_handoff', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      ])
      setReady(isPong(ping))
      setHandoff(toHandoff(restored))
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

  const startTask = async () => {
    const nextGoal = goal.trim()
    if (!nextGoal) return
    setLoading(true)
    setError('')
    try {
      const started = await window.api.cyberColleague.request(
        'brain_start',
        { goal: nextGoal },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )
      setHandoff(toHandoff(started))
      setReady(true)
      setGoal('')
      await executeTask('开始推进当前任务。')
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const executeTask = async (message: string) => {
    setLoading(true)
    setError('')
    try {
      const result = toExecutionResult(await window.api.cyberColleague.execute(message))
      if (result.handoff) setHandoff(result.handoff)
      if (result.reply) setLatestResult(result.reply)
    } catch (caught) {
      setError(toMessage(caught))
    } finally {
      setLoading(false)
    }
  }

  const nextAction = useMemo(() => {
    if (handoff.pending_steps.length > 0) return handoff.pending_steps[0]
    if (handoff.task_status === 'DELIVERED' || handoff.task_status === 'DONE') {
      return t('settings.cyberColleague.nextActions.complete')
    }
    return t(NEXT_ACTION_KEYS[handoff.current_phase] || NEXT_ACTION_KEYS.quick_intake)
  }, [handoff, t])

  return (
    <SettingsContentColumn theme={theme} innerClassName="space-y-5 pb-8">
      <div className="space-y-1">
        <SettingTitle>{t('settings.cyberColleague.title')}</SettingTitle>
        <p className="text-foreground-muted text-sm leading-6">{t('settings.cyberColleague.description')}</p>
        <div className="flex items-start gap-2 pt-2 text-foreground-muted text-xs leading-5">
          <Workflow className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{t('settings.cyberColleague.orchestrationDescription')}</span>
        </div>
      </div>

      {error ? (
        <Alert
          type="error"
          showIcon
          message={
            ready === false ? t('settings.cyberColleague.unavailable') : t('settings.cyberColleague.operationFailed')
          }
          description={error}
          action={
            <Button variant="outline" size="sm" onClick={() => void refresh()} loading={loading}>
              <RotateCcw />
              {t('settings.cyberColleague.retry')}
            </Button>
          }
        />
      ) : (
        <Alert
          type={ready ? 'success' : 'info'}
          showIcon
          message={
            ready === null
              ? t('settings.cyberColleague.checking')
              : ready
                ? t('settings.cyberColleague.ready')
                : t('settings.cyberColleague.unavailable')
          }
          description={t('settings.cyberColleague.readinessDescription')}
        />
      )}

      <SettingGroup theme={theme} className="space-y-3">
        <div className="flex items-center justify-between gap-3">
          <SettingTitle>{t('settings.cyberColleague.currentTask')}</SettingTitle>
          {handoff.goal && (
            <Badge variant="outline">
              <CircleDot />
              {t(STATUS_KEYS[handoff.task_status] || STATUS_KEYS.NEW)}
            </Badge>
          )}
        </div>

        {handoff.goal ? (
          <div className="rounded-xl border border-border/70 bg-background-subtle p-4">
            <div className="font-medium text-foreground text-sm">{handoff.goal}</div>
            <dl className="mt-4 grid gap-3 sm:grid-cols-3">
              <StatusItem
                label={t('settings.cyberColleague.phase')}
                value={t(PHASE_KEYS[handoff.current_phase] || PHASE_KEYS.quick_intake)}
              />
              <StatusItem label={t('settings.cyberColleague.nextAction')} value={nextAction} />
              <StatusItem
                label={t('settings.cyberColleague.progress')}
                value={t('settings.cyberColleague.progressValue', {
                  completed: handoff.completed_steps.length,
                  pending: handoff.pending_steps.length
                })}
              />
            </dl>
          </div>
        ) : (
          <div className="rounded-xl border border-border/70 border-dashed px-4 py-6 text-center">
            <CheckCircle2 className="mx-auto size-5 text-foreground-muted" />
            <p className="mt-2 text-foreground-muted text-sm">{t('settings.cyberColleague.noTask')}</p>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => void refresh()} loading={loading}>
            <RotateCcw />
            {t('settings.cyberColleague.resume')}
          </Button>
          {handoff.goal && (
            <Button onClick={() => void executeTask('继续推进当前任务。')} loading={loading}>
              <Play />
              {t('settings.cyberColleague.continueAutomatically')}
            </Button>
          )}
        </div>
      </SettingGroup>

      {latestResult && (
        <SettingGroup theme={theme} className="space-y-2">
          <SettingTitle>{t('settings.cyberColleague.latestResult')}</SettingTitle>
          <p className="whitespace-pre-wrap rounded-xl border border-border/70 bg-background-subtle p-4 text-foreground text-sm leading-6">
            {latestResult}
          </p>
        </SettingGroup>
      )}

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
          className="min-h-24 resize-none text-sm"
          maxLength={2000}
        />
        <Button onClick={() => void startTask()} disabled={!goal.trim()} loading={loading}>
          <Play />
          {t('settings.cyberColleague.start')}
        </Button>
      </SettingGroup>
    </SettingsContentColumn>
  )
}

function StatusItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-foreground-muted text-xs">{label}</dt>
      <dd className="mt-1 break-words text-foreground text-sm">{value}</dd>
    </div>
  )
}

function isPong(value: unknown): boolean {
  return Boolean(value && typeof value === 'object' && 'pong' in value && value.pong === true)
}

function toHandoff(value: unknown): BrainHandoff {
  if (!value || typeof value !== 'object') return EMPTY_HANDOFF
  const record = value as Record<string, unknown>
  return {
    session_id: typeof record.session_id === 'string' ? record.session_id : '',
    goal: typeof record.goal === 'string' ? record.goal : '',
    current_phase: typeof record.current_phase === 'string' ? record.current_phase : 'quick_intake',
    task_status: typeof record.task_status === 'string' ? record.task_status : 'NEW',
    pending_steps: stringList(record.pending_steps),
    completed_steps: stringList(record.completed_steps)
  }
}

function toExecutionResult(value: unknown): { reply: string; handoff?: BrainHandoff } {
  if (!value || typeof value !== 'object') return { reply: '' }
  const record = value as Record<string, unknown>
  return {
    reply: typeof record.reply === 'string' ? record.reply : '',
    handoff: record.handoff && typeof record.handoff === 'object' ? toHandoff(record.handoff) : undefined
  }
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []
}

function toMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error)
  return message.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, '')
}

export default CyberColleagueSettings
