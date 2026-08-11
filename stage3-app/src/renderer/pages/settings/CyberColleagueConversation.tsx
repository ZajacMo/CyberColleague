import { Button, Textarea } from '@cherrystudio/ui'
import { AppLogo } from '@renderer/config/env'
import { ArrowUp, CircleAlert, LoaderCircle, MessageCircle } from 'lucide-react'
import type { KeyboardEvent, ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

export type ConversationTurn = {
  role: 'assistant' | 'user'
  content: string
}

export type ConversationActivity = 'failed' | 'running'

type ConversationThreadProps = {
  turns: ConversationTurn[]
  streamingReply?: string
  activity?: ConversationActivity
  activityAction?: ReactNode
  activityDetail?: ReactNode
  className?: string
  emptyAction?: ReactNode
}

export function ConversationThread({
  turns,
  streamingReply = '',
  activity,
  activityAction,
  activityDetail,
  className = '',
  emptyAction
}: ConversationThreadProps) {
  const { t } = useTranslation()
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [activity, streamingReply, turns.length])

  if (turns.length === 0 && !streamingReply && !activity) {
    return (
      <div
        className={`flex min-h-36 flex-col items-center justify-center gap-3 rounded-xl border border-border-muted border-dashed px-6 py-8 text-center ${className}`}>
        <span className="flex size-9 items-center justify-center rounded-full bg-background-subtle text-foreground-muted">
          <MessageCircle className="size-4" aria-hidden="true" />
        </span>
        <div className="max-w-md">
          <div className="font-medium text-foreground text-sm">
            {t('settings.cyberColleague.conversationEmptyTitle')}
          </div>
          <p className="mt-1 text-foreground-muted text-xs leading-5">
            {t('settings.cyberColleague.conversationEmptyDescription')}
          </p>
        </div>
        {emptyAction}
      </div>
    )
  }

  return (
    <div
      className={`max-h-96 space-y-4 overflow-y-auto rounded-xl border border-border-muted bg-background px-4 py-4 ${className}`}
      aria-live="polite">
      {turns.map((turn, index) => (
        <ConversationMessage key={`${turn.role}-${index}-${turn.content.slice(0, 16)}`} turn={turn} />
      ))}
      {streamingReply && <ConversationMessage turn={{ role: 'assistant', content: streamingReply }} streaming />}
      {activity && <ConversationActivityMessage activity={activity} action={activityAction} detail={activityDetail} />}
      <div ref={endRef} />
    </div>
  )
}

function ConversationActivityMessage({
  activity,
  action,
  detail
}: {
  activity: ConversationActivity
  action?: ReactNode
  detail?: ReactNode
}) {
  const { t } = useTranslation()
  const running = activity === 'running'

  return (
    <div className="flex items-start gap-2.5" role="status">
      <img src={AppLogo} alt="" className="size-7 shrink-0 rounded-lg" draggable={false} />
      <div className="max-w-[82%]">
        <div className="mb-1 text-[11px] text-foreground-muted">{t('settings.cyberColleague.colleagueName')}</div>
        <div
          className={`flex items-start gap-2 rounded-xl px-3 py-2 text-left text-sm leading-6 ${
            running ? 'bg-background-subtle text-foreground' : 'bg-destructive/10 text-destructive'
          }`}>
          {running ? (
            <LoaderCircle className="mt-1 size-4 shrink-0 animate-spin" aria-hidden="true" />
          ) : (
            <CircleAlert className="mt-1 size-4 shrink-0" aria-hidden="true" />
          )}
          <div>
            <div className="font-medium">
              {t(running ? 'settings.cyberColleague.executionStarted' : 'settings.cyberColleague.executionStartFailed')}
            </div>
            <div className={running ? 'text-foreground-muted' : ''}>
              {running
                ? detail || t('settings.cyberColleague.executionRunning')
                : t('settings.cyberColleague.executionStartFailedDescription')}
            </div>
            {action && <div className="mt-2">{action}</div>}
          </div>
        </div>
      </div>
    </div>
  )
}

function ConversationMessage({ turn, streaming = false }: { turn: ConversationTurn; streaming?: boolean }) {
  const { t } = useTranslation()
  const assistant = turn.role === 'assistant'

  return (
    <div className={`flex items-start gap-2.5 ${assistant ? '' : 'justify-end'}`}>
      {assistant && <img src={AppLogo} alt="" className="size-7 shrink-0 rounded-lg" draggable={false} />}
      <div className={`max-w-[82%] ${assistant ? '' : 'text-right'}`}>
        <div className="mb-1 text-[11px] text-foreground-muted">
          {assistant ? t('settings.cyberColleague.colleagueName') : t('settings.cyberColleague.you')}
        </div>
        <div
          className={`whitespace-pre-wrap rounded-xl px-3 py-2 text-left text-foreground text-sm leading-6 ${
            assistant ? 'bg-background-subtle' : 'bg-secondary'
          }`}>
          {turn.content}
          {streaming && <span className="ml-1 inline-block size-1.5 animate-pulse rounded-full bg-primary" />}
        </div>
      </div>
    </div>
  )
}

type ConversationComposerProps = {
  value: string
  onValueChange: (value: string) => void
  onSend: () => void
  sending?: boolean
  disabled?: boolean
  leadingAction?: ReactNode
  compact?: boolean
}

export function ConversationComposer({
  value,
  onValueChange,
  onSend,
  sending = false,
  disabled = false,
  leadingAction,
  compact = false
}: ConversationComposerProps) {
  const { t } = useTranslation()

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (value.trim() && !sending && !disabled) onSend()
  }

  return (
    <div className="rounded-xl border border-input bg-background p-2 focus-within:ring-2 focus-within:ring-ring/50">
      <Textarea.Input
        aria-label={t('settings.cyberColleague.conversationInputLabel')}
        value={value}
        onValueChange={onValueChange}
        onKeyDown={handleKeyDown}
        placeholder={t('settings.cyberColleague.conversationPlaceholder')}
        className={`${compact ? 'min-h-16' : 'min-h-20'} resize-none border-0 bg-transparent p-1 text-sm shadow-none focus-visible:ring-0`}
        maxLength={8000}
      />
      <div className="mt-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1">{leadingAction}</div>
        <div className="flex items-center gap-2">
          <span className="hidden text-[11px] text-foreground-muted sm:inline">
            {t('settings.cyberColleague.sendHint')}
          </span>
          <Button
            size="icon-sm"
            onClick={onSend}
            disabled={!value.trim() || disabled}
            loading={sending}
            aria-label={t('settings.cyberColleague.sendMessage')}>
            <ArrowUp />
          </Button>
        </div>
      </div>
    </div>
  )
}
