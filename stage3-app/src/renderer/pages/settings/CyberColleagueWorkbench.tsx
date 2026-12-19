import { Button } from '@cherrystudio/ui'
import { Brain, Check, Circle, ClipboardList, Eye, FileText, Hammer, Search } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { ConversationTurn } from './CyberColleagueConversation'

export type ProjectPhase = 'quick_intake' | 'deep_research' | 'execution'
type Memory = { id: string; title: string; content: string }
type Finding = { id: string; title: string; summary: string; evidence: string; verified: boolean }
export type ProjectSnapshot = {
  goal: string
  conversation: ConversationTurn[]
  phase: ProjectPhase
  status: string
  pending: string[]
  completed: string[]
  questions: string[]
  assumptions: string[]
  facts: string[]
  constraints: string[]
  materials: Array<{ id: string; title: string; source: string }>
  findings: Finding[]
  memories: Record<string, Memory[]>
}

const PHASES = [
  { id: 'quick_intake', Icon: Eye },
  { id: 'deep_research', Icon: Search },
  { id: 'execution', Icon: Hammer }
] as const
const text = (value: unknown) => (typeof value === 'string' ? value.trim() : '')
const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
const rows = (value: unknown) => (Array.isArray(value) ? value.map(record) : [])
const strings = (value: unknown) => (Array.isArray(value) ? value.map(text).filter(Boolean) : [])

export function toProjectSnapshot(value: unknown): ProjectSnapshot {
  const data = record(value)
  const layerData = record(data.memory_by_layer)
  const memories = Object.fromEntries(
    Object.entries(layerData).map(([layer, items]) => [
      layer,
      rows(items).map((item) => ({ id: text(item.id), title: text(item.title), content: text(item.content) }))
    ])
  )
  const facts =
    typeof data.known_facts === 'string'
      ? [data.known_facts]
      : Object.entries(record(data.known_facts))
          .map(([key, value]) => `${key}: ${typeof value === 'string' ? value : (JSON.stringify(value) ?? '')}`)
          .filter((item) => !item.endsWith(': '))
  return {
    goal: text(data.goal),
    conversation: rows(data.conversation)
      .map((item) => ({
        role: item.role === 'user' ? 'user' : 'assistant',
        content: text(item.content)
      }))
      .filter((item) => item.content) as ConversationTurn[],
    phase: PHASES.some((phase) => phase.id === data.current_phase)
      ? (data.current_phase as ProjectPhase)
      : 'quick_intake',
    status: text(data.task_status),
    pending: strings(data.pending_steps),
    completed: strings(data.completed_steps),
    questions: [
      ...new Set([...strings(data.missing_questions), ...strings(data.deep_questions), ...strings(data.open_questions)])
    ],
    assumptions: strings(data.assumptions),
    facts,
    constraints: rows(record(data.checklist).slots)
      .filter((slot) => slot.key !== 'goal' && (slot.status === 'filled' || slot.status === 'confirmed'))
      .map((slot) => text(slot.value))
      .filter(Boolean),
    materials: rows(data.materials).map((item) => ({
      id: text(item.id),
      title: text(item.title),
      source: text(item.source)
    })),
    findings: rows(data.research_findings).map((item) => ({
      id: text(item.item_id),
      title: text(item.title),
      summary: text(item.summary),
      evidence: text(item.evidence_excerpt),
      verified: item.read_ok === true && item.analysis_ok !== false
    })),
    memories
  }
}

export function CyberColleagueWorkbench({
  snapshot,
  children,
  busy,
  onContinue
}: {
  snapshot: ProjectSnapshot
  children: ReactNode
  busy: boolean
  onContinue: (message: string) => void
}) {
  const { t } = useTranslation()
  const [view, setView] = useState<ProjectPhase>(snapshot.phase)
  useEffect(() => setView(snapshot.phase), [snapshot.phase])
  const key = 'settings.cyberColleague.workbench'
  const memoryCount = Object.values(snapshot.memories).reduce((sum, items) => sum + items.length, 0)

  return (
    <div className="space-y-5">
      <nav className="grid grid-cols-3 border-border-muted border-b" aria-label={t(`${key}.stages`)}>
        {PHASES.map(({ id, Icon }, index) => (
          <button
            key={id}
            type="button"
            aria-pressed={view === id}
            onClick={() => setView(id)}
            className={`flex min-h-16 min-w-0 items-center gap-3 border-b-2 px-3 py-3 text-left transition-colors ${view === id ? 'border-primary bg-primary/5 text-foreground' : 'border-transparent text-foreground-muted hover:bg-background-subtle'}`}>
            <Icon className="size-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0">
              <span className="block text-[11px]">
                0{index + 1}
                {snapshot.phase === id && <span className="ml-2 text-success">{t(`${key}.current`)}</span>}
              </span>
              <span className="block break-words font-medium text-sm">
                {t(`settings.cyberColleague.phaseNames.${id}`)}
              </span>
            </span>
          </button>
        ))}
      </nav>

      <div className="grid items-start gap-6 min-[880px]:grid-cols-[minmax(0,1fr)_260px]">
        <main className="min-w-0 space-y-5">
          <section className="space-y-3" aria-label={t(`${key}.currentWork`)}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-base">{t(`${key}.currentWork`)}</h2>
              {snapshot.status && (
                <span className="text-foreground-muted text-xs">
                  {t(`settings.cyberColleague.status.${snapshot.status}`, { defaultValue: snapshot.status })}
                </span>
              )}
              {snapshot.goal && view !== 'quick_intake' && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() =>
                    onContinue(t(`${key}.${view === 'deep_research' ? 'researchPrompt' : 'executionPrompt'}`))
                  }>
                  {view === 'deep_research' ? <Search /> : <Hammer />}
                  {t(`${key}.${view === 'deep_research' ? 'researchAction' : 'executionAction'}`)}
                </Button>
              )}
            </div>
            {view === 'quick_intake' && (
              <div className="flex flex-wrap gap-4 text-foreground-muted text-xs">
                <span>{t(`${key}.sourceCount`, { count: snapshot.materials.length })}</span>
                <span>{t(`${key}.questionCount`, { count: snapshot.questions.length })}</span>
              </div>
            )}
            {view === 'deep_research' && (
              <div className="max-h-72 divide-y divide-border-muted overflow-y-auto pr-2">
                {snapshot.findings.length === 0 && (
                  <p className="py-4 text-foreground-muted text-sm">{t(`${key}.noFindings`)}</p>
                )}
                {snapshot.findings.map((finding, index) => (
                  <article key={finding.id || index} className="space-y-2 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-medium text-sm">{finding.title}</h3>
                      <span className={`text-xs ${finding.verified ? 'text-success' : 'text-warning'}`}>
                        {t(`${key}.${finding.verified ? 'evidenceRead' : 'unverified'}`)}
                      </span>
                    </div>
                    <p className="whitespace-pre-wrap break-words text-sm leading-6">{finding.summary}</p>
                    {finding.evidence && (
                      <details className="text-foreground-muted text-xs">
                        <summary className="cursor-pointer">{t('settings.cyberColleague.showEvidence')}</summary>
                        <p className="mt-2 whitespace-pre-wrap leading-5">{finding.evidence}</p>
                      </details>
                    )}
                  </article>
                ))}
              </div>
            )}
            {view === 'execution' && (
              <div className="max-h-72 space-y-3 overflow-y-auto pr-2">
                <ol className="space-y-2" aria-label={t(`${key}.plan`)}>
                  {snapshot.completed.map((step, index) => (
                    <li key={`done-${index}`} className="flex items-start gap-2 text-sm">
                      <Check className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
                      <span className="break-words">{step}</span>
                      <span className="sr-only">{t(`${key}.complete`)}</span>
                    </li>
                  ))}
                  {snapshot.pending.map((step, index) => (
                    <li key={`pending-${index}`} className="flex items-start gap-2 text-sm">
                      <Circle className="mt-0.5 size-4 shrink-0 text-foreground-muted" aria-hidden="true" />
                      <span className="break-words">{step}</span>
                    </li>
                  ))}
                </ol>
                {!snapshot.pending.length && !snapshot.completed.length && (
                  <p className="py-3 text-foreground-muted text-sm">{t(`${key}.noPlan`)}</p>
                )}
                <MemorySection
                  title={t(`${key}.executionRecords`)}
                  items={snapshot.memories.execution || []}
                  empty={t(`${key}.noExecutionRecords`)}
                />
              </div>
            )}
          </section>
          {children}
        </main>

        <aside
          className="min-w-0 space-y-5 border-border-muted border-t pt-5 min-[880px]:border-t-0 min-[880px]:border-l min-[880px]:pt-0 min-[880px]:pl-5"
          aria-label={t(`${key}.sharedMemory`)}>
          <div className="flex items-center gap-2">
            <Brain className="size-4 text-foreground-muted" aria-hidden="true" />
            <h2 className="font-semibold text-base">{t(`${key}.sharedMemory`)}</h2>
            <span className="ml-auto text-foreground-muted text-xs">{memoryCount}</span>
          </div>
          <section className="space-y-2">
            <h3 className="font-medium text-foreground-muted text-xs">{t('settings.cyberColleague.currentTask')}</h3>
            <p className="whitespace-pre-wrap break-words text-sm leading-6">{snapshot.goal || t(`${key}.noGoal`)}</p>
          </section>
          <TextSection title={t(`${key}.constraints`)} items={snapshot.constraints} empty={t(`${key}.noConstraints`)} />
          <TextSection title={t(`${key}.facts`)} items={snapshot.facts} empty={t(`${key}.noFacts`)} />
          <TextSection title={t(`${key}.questions`)} items={snapshot.questions} empty={t(`${key}.noQuestions`)} />
          {snapshot.assumptions.length > 0 && (
            <TextSection title={t(`${key}.assumptions`)} items={snapshot.assumptions} />
          )}
          <section className="space-y-2">
            <div className="flex items-center gap-2">
              <FileText className="size-3.5 text-foreground-muted" aria-hidden="true" />
              <h3 className="font-medium text-foreground-muted text-xs">{t(`${key}.sources`)}</h3>
            </div>
            {snapshot.materials.length ? (
              <ul className="space-y-2">
                {snapshot.materials.map((item, index) => (
                  <li key={item.id || index} className="break-words text-sm">
                    {item.title}
                    <span className="ml-2 text-foreground-muted text-xs">{item.source}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-foreground-muted text-xs">{t(`${key}.noSources`)}</p>
            )}
          </section>
          <MemorySection
            title={t(`${key}.decisions`)}
            items={snapshot.memories.working || []}
            empty={t(`${key}.noDecisions`)}
          />
          <MemorySection
            title={t(`${key}.longTerm`)}
            items={snapshot.memories.long_term || []}
            empty={t(`${key}.noLongTerm`)}
          />
        </aside>
      </div>
    </div>
  )
}

function TextSection({ title, items, empty }: { title: string; items: string[]; empty?: string }) {
  return (
    <section className="space-y-2">
      <h3 className="font-medium text-foreground-muted text-xs">{title}</h3>
      {items.length ? (
        <ul className="space-y-2">
          {items.map((item, index) => (
            <li key={index} className="whitespace-pre-wrap break-words text-sm leading-6">
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-foreground-muted text-xs">{empty}</p>
      )}
    </section>
  )
}

function MemorySection({ title, items, empty }: { title: string; items: Memory[]; empty: string }) {
  return (
    <section className="space-y-2">
      <div className="flex items-center gap-2">
        <ClipboardList className="size-3.5 text-foreground-muted" aria-hidden="true" />
        <h3 className="font-medium text-foreground-muted text-xs">{title}</h3>
      </div>
      {items.length ? (
        items.map((item, index) => (
          <details key={item.id || index} className="text-sm">
            <summary className="cursor-pointer break-words">{item.title || item.content.slice(0, 80)}</summary>
            <p className="mt-2 whitespace-pre-wrap break-words text-foreground-muted text-xs leading-5">
              {item.content}
            </p>
          </details>
        ))
      ) : (
        <p className="text-foreground-muted text-xs">{empty}</p>
      )}
    </section>
  )
}
