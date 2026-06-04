import { Button, Input, Textarea } from '@cherrystudio/ui'
import { Navbar, NavbarCenter } from '@renderer/components/app/Navbar'
import { useNavigate } from '@tanstack/react-router'
import type { FC } from 'react'
import { useEffect, useState } from 'react'

import { useCyberColleagueAgentHandoff } from './useCyberColleagueAgentHandoff'

type ChecklistSlot = {
  key: string
  description: string
  status: string
  value?: unknown
}

type Checklist = {
  goal: string
  slots: ChecklistSlot[]
  summaries?: unknown
}

type Progress = {
  filled: number
  total: number
}

type ChecklistResult = {
  checklist?: Checklist
  progress?: Progress
}

type StudyMaterial = {
  item_id: string
  title: string
  summary: string
  questions?: string[]
  read_ok?: boolean
}

type StudyMaterialsResult = ChecklistResult & {
  results?: StudyMaterial[]
}

type AskMissingResult = {
  questions?: string[]
}

type PingResult = {
  pong?: boolean
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function stringifyValue(value: unknown): string {
  if (typeof value === 'string') {
    return value
  }

  if (value === null || value === undefined) {
    return ''
  }

  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

export function buildHandoffText(goal: string, checklist: Checklist | null, studyResults: StudyMaterial[]): string {
  const taskGoal = (checklist?.goal || goal).trim()
  const filledSlots = checklist?.slots
    .filter((slot) => slot.status === 'filled')
    .map((slot) => ({
      description: slot.description.trim(),
      value: stringifyValue(slot.value).trim()
    }))
    .filter((slot) => slot.description && slot.value)

  const lines = [
    '这是一个已经通过 CyberColleague 收集好背景信息的任务，请你接手推进并直接执行。',
    '',
    '任务目标：',
    taskGoal || '未填写',
    '',
    '已确认信息：'
  ]

  if (filledSlots?.length) {
    filledSlots.forEach((slot, index) => {
      lines.push(`${index + 1}. ${slot.description}：${slot.value}`)
    })
  } else {
    lines.push('暂无已填清单项。')
  }

  if (studyResults.length > 0) {
    lines.push('', '精读摘要：')
    studyResults.forEach((result, index) => {
      const title = result.title.trim() || result.item_id
      const summary = result.summary.trim()
      lines.push(`${index + 1}. ${title}`)
      if (summary) {
        lines.push(summary)
      }
    })
  }

  lines.push(
    '',
    '请基于以上上下文继续推进：必要时制定步骤、调用可用工具，并完成可执行产出；如果仍缺关键信息，只追问会阻塞执行的问题。'
  )

  return lines.join('\n')
}

const CyberColleaguePage: FC = () => {
  const navigate = useNavigate()
  const { handoffToAgent } = useCyberColleagueAgentHandoff()
  const [goal, setGoal] = useState('')
  const [pingStatus, setPingStatus] = useState('checking')
  const [checklist, setChecklist] = useState<Checklist | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [ingestText, setIngestText] = useState('')
  const [studyResults, setStudyResults] = useState<StudyMaterial[]>([])
  const [missingQuestions, setMissingQuestions] = useState<string[]>([])
  const [error, setError] = useState('')
  const [isStarting, setIsStarting] = useState(false)
  const [isIngesting, setIsIngesting] = useState(false)
  const [isStudying, setIsStudying] = useState(false)
  const [isAskingMissing, setIsAskingMissing] = useState(false)
  const [isHandingOff, setIsHandingOff] = useState(false)
  const [handoffMode, setHandoffMode] = useState<'agent' | 'chat'>('agent')
  const [handoffStatus, setHandoffStatus] = useState('')

  useEffect(() => {
    let disposed = false

    async function ping() {
      try {
        const result = (await window.api.cyberColleague.request('ping', {})) as PingResult
        if (!disposed) {
          setPingStatus(result.pong ? 'connected' : 'failed')
        }
      } catch (error) {
        if (!disposed) {
          setPingStatus(`failed: ${getErrorMessage(error)}`)
        }
      }
    }

    void ping()

    return () => {
      disposed = true
    }
  }, [])

  const callBridge = async <T,>(method: string, params?: unknown): Promise<T | null> => {
    setError('')

    try {
      return (await window.api.cyberColleague.request(method, params)) as T
    } catch (error) {
      setError(getErrorMessage(error))
      return null
    }
  }

  const applyChecklistResult = (result: ChecklistResult | null) => {
    if (!result) {
      return
    }

    if (result.checklist) {
      setChecklist(result.checklist)
    }

    if (result.progress) {
      setProgress(result.progress)
    }
  }

  const handleStartTask = async () => {
    setIsStarting(true)

    try {
      const result = await callBridge<ChecklistResult>('start_task', { goal })
      setStudyResults([])
      setMissingQuestions([])
      applyChecklistResult(result)
    } finally {
      setIsStarting(false)
    }
  }

  const handleIngest = async () => {
    setIsIngesting(true)

    try {
      const result = await callBridge<ChecklistResult>('ingest', { text: ingestText })
      applyChecklistResult(result)

      if (result) {
        setIngestText('')
      }
    } finally {
      setIsIngesting(false)
    }
  }

  const handleStudyMaterials = async () => {
    setIsStudying(true)

    try {
      const result = await callBridge<StudyMaterialsResult>('study_materials', {})
      applyChecklistResult(result)
      setStudyResults(result?.results ?? [])
    } finally {
      setIsStudying(false)
    }
  }

  const handleAskMissing = async () => {
    setIsAskingMissing(true)

    try {
      const result = await callBridge<AskMissingResult>('ask_missing', {})
      setMissingQuestions(result?.questions ?? [])
    } finally {
      setIsAskingMissing(false)
    }
  }

  const handoffToChat = async (handoffText: string) => {
    try {
      await navigate({
        to: '/app/chat',
        state: { cyberColleagueHandoff: handoffText } as never
      })
      setHandoffStatus('已降级为普通对话交接。')
    } catch (error) {
      try {
        await navigator.clipboard.writeText(handoffText)
        window.toast?.success?.('已复制交接文本，请在 Cherry 对话中粘贴发送。')
      } catch {
        setError(getErrorMessage(error))
      }
    }
  }

  const handleHandoffToCherry = async () => {
    const handoffText = buildHandoffText(goal, checklist, studyResults)

    setIsHandingOff(true)
    setError('')
    setHandoffStatus('')

    try {
      if (handoffMode === 'agent') {
        const sentToAgent = await handoffToAgent(handoffText)

        if (sentToAgent) {
          setHandoffStatus('已交给 Cherry Agent 自主执行。')
          return
        }

        window.toast?.info?.('Agent 路径不可用，已降级为普通对话交接。')
      }

      await handoffToChat(handoffText)
    } finally {
      setIsHandingOff(false)
    }
  }

  const isBusy = isStarting || isIngesting || isStudying || isAskingMissing || isHandingOff
  const canStart = goal.trim().length > 0
  const canIngest = Boolean(checklist) && ingestText.trim().length > 0
  const canUseChecklistActions = Boolean(checklist)

  return (
    <div className="flex h-[calc(100vh_-_var(--navbar-height))] flex-1 flex-col bg-background text-foreground">
      <Navbar>
        <NavbarCenter style={{ borderRight: 'none' }}>CyberColleague</NavbarCenter>
      </Navbar>

      <main className="flex flex-1 flex-col gap-5 overflow-auto px-6 py-5">
        <section className="flex max-w-3xl flex-col gap-3">
          <div className="text-sm text-foreground-secondary">Bridge: {pingStatus}</div>
          <div className="flex gap-2">
            <Input
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              placeholder="Goal"
              disabled={isBusy}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !isBusy && canStart) {
                  void handleStartTask()
                }
              }}
            />
            <Button onClick={handleStartTask} loading={isStarting} disabled={isBusy || !canStart}>
              开始任务
            </Button>
          </div>
          {error && <div className="text-sm text-error-text">{error}</div>}
          {handoffStatus && <div className="text-sm text-foreground-secondary">{handoffStatus}</div>}
        </section>

        {checklist && (
          <>
            <section className="flex max-w-3xl flex-col gap-3">
              <div className="text-base font-medium">{checklist.goal || goal}</div>
            </section>

            <section className="flex max-w-3xl flex-col gap-3">
              <div className="flex items-center justify-between gap-3">
                <div className="text-sm font-medium">补充信息</div>
                <div className="flex items-center gap-3">
                  {progress && (
                    <div className="text-sm text-foreground-secondary">
                      已知 {progress.filled} / 共 {progress.total}
                    </div>
                  )}
                  <div className="flex items-center gap-1 text-xs text-foreground-secondary">
                    <span>执行方式:</span>
                    <button
                      type="button"
                      onClick={() => setHandoffMode('agent')}
                      disabled={isBusy}
                      className={
                        handoffMode === 'agent' ? 'font-medium text-foreground underline' : 'hover:underline'
                      }>
                      自主执行
                    </button>
                    <span>/</span>
                    <button
                      type="button"
                      onClick={() => setHandoffMode('chat')}
                      disabled={isBusy}
                      className={
                        handoffMode === 'chat' ? 'font-medium text-foreground underline' : 'hover:underline'
                      }>
                      对话执行
                    </button>
                  </div>
                  <Button
                    variant="default"
                    onClick={handleHandoffToCherry}
                    loading={isHandingOff}
                    disabled={isBusy || !canUseChecklistActions}>
                    {handoffMode === 'agent' ? '▶ 交给 Cherry 自主执行' : '▶ 交给 Cherry 对话'}
                  </Button>
                </div>
              </div>
              <Textarea.Input
                value={ingestText}
                onValueChange={setIngestText}
                placeholder="输入补充信息"
                disabled={isBusy}
                className="min-h-24"
              />
              <div>
                <Button onClick={handleIngest} loading={isIngesting} disabled={isBusy || !canIngest}>
                  补充
                </Button>
              </div>
            </section>

            <section className="flex max-w-3xl flex-col gap-3">
              <div className="text-sm font-medium">清单</div>
              <div className="flex flex-col overflow-hidden rounded-lg border border-border">
                {checklist.slots.map((slot) => {
                  const isFilled = slot.status === 'filled'
                  const value = stringifyValue(slot.value)

                  return (
                    <div key={slot.key} className="flex gap-3 border-b border-border px-4 py-3 last:border-b-0">
                      <span className="w-5 shrink-0 text-center">{isFilled ? '✓' : '✗'}</span>
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm text-foreground">{isFilled && value ? value : slot.description}</div>
                        {isFilled && value && (
                          <div className="mt-1 truncate text-xs text-foreground-secondary">{slot.description}</div>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            </section>

            <section className="flex max-w-3xl flex-col gap-3">
              <div className="flex items-center gap-2">
                <div className="text-sm font-medium">精读区</div>
                <Button
                  variant="outline"
                  onClick={handleStudyMaterials}
                  loading={isStudying}
                  disabled={isBusy || !canUseChecklistActions}>
                  精读材料
                </Button>
              </div>
              {studyResults.length > 0 && (
                <div className="flex flex-col overflow-hidden rounded-lg border border-border">
                  {studyResults.map((result) => (
                    <div key={result.item_id} className="border-b border-border px-4 py-3 last:border-b-0">
                      <div className="flex items-center gap-2 text-sm font-medium">
                        <span className="min-w-0 flex-1 truncate">{result.title}</span>
                        <span className="shrink-0 text-xs text-foreground-secondary">
                          {result.read_ok ? 'read_ok' : 'pending'}
                        </span>
                      </div>
                      <div className="mt-1 text-xs text-foreground-secondary">{result.summary.slice(0, 120)}</div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="flex max-w-3xl flex-col gap-3">
              <div className="flex items-center gap-2">
                <div className="text-sm font-medium">追问区</div>
                <Button
                  variant="outline"
                  onClick={handleAskMissing}
                  loading={isAskingMissing}
                  disabled={isBusy || !canUseChecklistActions}>
                  还缺什么
                </Button>
              </div>
              {missingQuestions.length > 0 && (
                <div className="flex flex-col gap-2 rounded-lg border border-border px-4 py-3">
                  <div className="text-sm text-foreground-secondary">助手想问你：</div>
                  <ul className="list-disc space-y-1 pl-5 text-sm text-foreground">
                    {missingQuestions.map((question) => (
                      <li key={question}>{question}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  )
}

export default CyberColleaguePage
