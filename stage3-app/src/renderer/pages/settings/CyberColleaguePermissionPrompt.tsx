import { Button } from '@cherrystudio/ui'
import { loggerService } from '@logger'
import { AskUserQuestionCard } from '@renderer/pages/home/Messages/Tools/AskUserQuestionCard'
import { useAppDispatch, useAppSelector } from '@renderer/store'
import { toolPermissionsActions } from '@renderer/store/toolPermissions'
import { ShieldAlert } from 'lucide-react'
import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'

const logger = loggerService.withContext('CyberColleaguePermissionPrompt')

type Props = {
  visible: boolean
}

/** Show managed-execution approvals that would otherwise be hidden outside chat. */
export function CyberColleaguePermissionPrompt({ visible }: Props) {
  const { t } = useTranslation()
  const dispatch = useAppDispatch()
  const request = useAppSelector(
    (state) =>
      Object.values(state.toolPermissions.requests)
        .filter((entry) => entry.status !== 'invoking')
        .sort((a, b) => a.createdAt - b.createdAt)[0] ?? null
  )

  const decide = useCallback(
    async (behavior: 'allow' | 'deny') => {
      if (!request) return
      dispatch(toolPermissionsActions.submissionSent({ requestId: request.requestId, behavior }))
      try {
        const response = await window.api.agentTools.respondToPermission({
          requestId: request.requestId,
          behavior,
          ...(behavior === 'allow'
            ? { updatedInput: request.input }
            : { message: t('agent.toolPermission.defaultDenyMessage') })
        })
        if (!response?.success) throw new Error('Permission response rejected by main process')
      } catch (error) {
        logger.error('Failed to answer managed execution permission request', error as Error)
        dispatch(toolPermissionsActions.submissionFailed({ requestId: request.requestId }))
        window.toast?.error?.(t('agent.toolPermission.error.sendFailed'))
      }
    },
    [dispatch, request, t]
  )

  if (!visible || !request) return null

  if (request.toolName === 'AskUserQuestion' || request.toolName === 'builtin_AskUserQuestion') {
    return (
      <AskUserQuestionCard
        key={request.requestId}
        toolResponse={{
          id: request.requestId,
          toolCallId: request.toolCallId,
          tool: { id: request.toolId, name: 'AskUserQuestion', type: 'builtin' },
          arguments: request.input,
          status: 'pending'
        }}
      />
    )
  }

  return (
    <section
      className="rounded-lg border border-warning/40 bg-warning/10 px-4 py-3"
      aria-live="assertive"
      aria-label={t('settings.cyberColleague.executionApprovalTitle')}>
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="font-medium text-foreground text-sm">
            {t('settings.cyberColleague.executionApprovalTitle')}
          </div>
          <p className="mt-1 text-foreground-muted text-xs leading-5">
            {t('settings.cyberColleague.executionApprovalDescription', { tool: request.toolName })}
          </p>
          {request.inputPreview && (
            <pre className="mt-2 max-h-28 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-background px-3 py-2 text-[11px] text-foreground-muted">
              {request.inputPreview}
            </pre>
          )}
          <div className="mt-3 flex justify-end gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={request.status !== 'pending'}
              onClick={() => void decide('deny')}>
              {t('settings.cyberColleague.executionApprovalDeny')}
            </Button>
            <Button size="sm" disabled={request.status !== 'pending'} onClick={() => void decide('allow')}>
              {t('settings.cyberColleague.executionApprovalAllow')}
            </Button>
          </div>
        </div>
      </div>
    </section>
  )
}
