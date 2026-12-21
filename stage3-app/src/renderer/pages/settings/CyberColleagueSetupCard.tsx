import { Button } from '@cherrystudio/ui'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, FileCheck2, KeyRound, Settings2, Sparkles } from 'lucide-react'
import { type FC, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

export type ExecutionModelItem = {
  id: string
  displayName: string
  provider: string
}

export type SetupStatusSnapshot = {
  bridgeReady: boolean
  intakeModel: {
    configured: boolean
    provider: string
    model: string
    baseUrl: string
  }
  voiceInput: {
    configured: boolean
    mode: 'doubao_realtime' | 'cloud_whisper' | 'unconfigured'
    model: string
  }
  executionModel: {
    configured: boolean
    selectedModelId: string
    selectedDisplayName: string
    pinnedModelId: string | null
    driftError: string
    availableModels: ExecutionModelItem[]
  }
}

export type QuickSetupPayload = {
  preset?: 'groq' | 'openai' | 'kimi'
  apiKey?: string
  baseUrl?: string
  intakeModel?: string
  asrApiKey?: string
  doubaoApiKey?: string
  executionModelId?: string
}

export function toSetupStatusSnapshot(value: unknown): SetupStatusSnapshot | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const record = value as Record<string, unknown>
  if (!('intake_model' in record) || !('execution_model' in record)) return null
  const intake = asRecord(record.intake_model)
  const voice = asRecord(record.voice_input)
  const exec = asRecord(record.execution_model)
  const rawMode = str(voice.mode)
  const voiceMode: SetupStatusSnapshot['voiceInput']['mode'] =
    rawMode === 'doubao_realtime' || rawMode === 'cloud_whisper' ? rawMode : 'unconfigured'
  const availableModels: ExecutionModelItem[] = Array.isArray(exec.availableModels)
    ? exec.availableModels
        .map(asRecord)
        .filter((item) => str(item.id))
        .map((item) => ({
          id: str(item.id),
          displayName: str(item.displayName) || str(item.id),
          provider: str(item.provider)
        }))
    : []

  return {
    bridgeReady: Boolean(record.bridge_ready),
    intakeModel: {
      configured: Boolean(intake.configured),
      provider: str(intake.provider),
      model: str(intake.model),
      baseUrl: str(intake.base_url)
    },
    voiceInput: {
      configured: Boolean(voice.configured),
      mode: voiceMode,
      model: str(voice.model)
    },
    executionModel: {
      configured: Boolean(exec.configured),
      selectedModelId: str(exec.selectedModelId),
      selectedDisplayName: str(exec.selectedDisplayName),
      pinnedModelId: str(exec.pinnedModelId) || null,
      driftError: str(exec.driftError),
      availableModels
    }
  }
}

type Props = {
  setup: SetupStatusSnapshot | null
  hasActiveTask: boolean
  sampleConflictPending: boolean
  sampleArtifactPath: string
  busy: boolean
  onSaveSetup: (payload: QuickSetupPayload) => Promise<void>
  onLoadSample: () => Promise<void>
  onResolveSample: (choice: 'hybrid' | 'waiver') => Promise<void>
  onOpenProviders: () => void
}

export const CyberColleagueSetupCard: FC<Props> = ({
  setup,
  hasActiveTask,
  sampleConflictPending,
  sampleArtifactPath,
  busy,
  onSaveSetup,
  onLoadSample,
  onResolveSample,
  onOpenProviders
}) => {
  const { t } = useTranslation()
  const needsInitialKey = Boolean(setup && (!setup.intakeModel.configured || setup.executionModel.driftError))
  const [expanded, setExpanded] = useState(false)
  const [preset, setPreset] = useState<'groq' | 'openai' | 'kimi'>('groq')
  const [apiKey, setApiKey] = useState('')
  const [baseUrl, setBaseUrl] = useState('')
  const [intakeModel, setIntakeModel] = useState('')
  const [doubaoKey, setDoubaoKey] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (needsInitialKey) setExpanded(true)
  }, [needsInitialKey])

  const handleSaveKeys = async () => {
    if (!apiKey.trim() && !doubaoKey.trim()) return
    setSaving(true)
    try {
      await onSaveSetup({
        preset,
        apiKey: apiKey.trim(),
        baseUrl: baseUrl.trim(),
        intakeModel: intakeModel.trim(),
        doubaoApiKey: doubaoKey.trim()
      })
      setApiKey('')
      setDoubaoKey('')
      setExpanded(false)
    } finally {
      setSaving(false)
    }
  }

  const handleSelectExecutionModel = async (nextModelId: string) => {
    setSaving(true)
    try {
      await onSaveSetup({ executionModelId: nextModelId })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-3">
      {setup && (
        <section
          className="space-y-3 border-border-muted border-b pb-4"
          aria-label={t('settings.cyberColleague.setup.title')}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" role="status">
              <StatusPill
                ok={setup.intakeModel.configured}
                text={
                  setup.intakeModel.configured
                    ? t('settings.cyberColleague.setup.intakeReady', {
                        model: setup.intakeModel.model || setup.intakeModel.provider
                      })
                    : t('settings.cyberColleague.setup.intakeMissing')
                }
              />
              <StatusPill
                ok={setup.voiceInput.configured}
                text={
                  setup.voiceInput.configured
                    ? t('settings.cyberColleague.setup.voiceReady', {
                        model: setup.voiceInput.model
                      })
                    : t('settings.cyberColleague.setup.voiceFallback')
                }
              />
              <StatusPill
                ok={setup.executionModel.configured}
                text={
                  setup.executionModel.configured
                    ? t('settings.cyberColleague.setup.executionReady', {
                        model: setup.executionModel.selectedDisplayName || setup.executionModel.selectedModelId
                      })
                    : t('settings.cyberColleague.setup.executionMissing')
                }
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {setup.executionModel.availableModels.length > 0 && (
                <label className="flex items-center gap-1.5 text-foreground-muted text-xs">
                  <span>{t('settings.cyberColleague.setup.executionPickerLabel')}</span>
                  <select
                    aria-label={t('settings.cyberColleague.setup.executionPickerLabel')}
                    value={setup.executionModel.pinnedModelId ?? setup.executionModel.selectedModelId}
                    disabled={busy || saving}
                    onChange={(event) => void handleSelectExecutionModel(event.target.value)}
                    className="h-7 max-w-52 rounded-md border border-border-muted bg-background px-2 text-foreground text-xs">
                    {setup.executionModel.availableModels.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.displayName}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <Button
                variant="outline"
                size="sm"
                aria-expanded={expanded}
                onClick={() => setExpanded((current) => !current)}>
                <KeyRound className="size-3.5" />
                {t('settings.cyberColleague.setup.quickConfigButton')}
                {expanded ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
              </Button>
            </div>
          </div>

          {setup.executionModel.driftError && (
            <p className="text-destructive text-xs leading-5" role="alert">
              {setup.executionModel.driftError}
            </p>
          )}

          {expanded && (
            <div className="space-y-3 border-border-muted border-t pt-3">
              <p className="text-foreground-muted text-xs leading-5">
                {t('settings.cyberColleague.setup.oneKeyGuide')}
              </p>
              <div className="grid gap-3 min-[760px]:grid-cols-3">
                <label className="space-y-1 text-xs">
                  <span className="block text-foreground-muted">
                    {t('settings.cyberColleague.setup.presetLabel')}
                  </span>
                  <select
                    value={preset}
                    onChange={(event) => setPreset(event.target.value as 'groq' | 'openai' | 'kimi')}
                    className="h-8 w-full rounded-md border border-border-muted bg-background px-2.5 text-foreground text-xs">
                    <option value="groq">{t('settings.cyberColleague.setup.presetGroq')}</option>
                    <option value="openai">{t('settings.cyberColleague.setup.presetOpenai')}</option>
                    <option value="kimi">{t('settings.cyberColleague.setup.presetKimi')}</option>
                  </select>
                </label>

                <label className="space-y-1 text-xs">
                  <span className="block text-foreground-muted">
                    {t('settings.cyberColleague.setup.apiKeyLabel')}
                  </span>
                  <input
                    type="password"
                    value={apiKey}
                    onChange={(event) => setApiKey(event.target.value)}
                    placeholder={t('settings.cyberColleague.setup.apiKeyPlaceholder')}
                    className="h-8 w-full rounded-md border border-border-muted bg-background px-2.5 text-foreground text-xs"
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="block text-foreground-muted">
                    {t('settings.cyberColleague.setup.optionalEndpointLabel')}
                  </span>
                  <input
                    type="text"
                    value={baseUrl}
                    onChange={(event) => setBaseUrl(event.target.value)}
                    placeholder={
                      preset === 'groq'
                        ? 'https://api.groq.com/openai/v1'
                        : preset === 'openai'
                          ? 'https://api.openai.com/v1'
                          : 'https://api.kimi.com/coding/v1'
                    }
                    className="h-8 w-full rounded-md border border-border-muted bg-background px-2.5 text-foreground text-xs"
                  />
                </label>
              </div>

              <div className="grid gap-3 min-[760px]:grid-cols-2">
                <label className="space-y-1 text-xs">
                  <span className="block text-foreground-muted">
                    {t('settings.cyberColleague.setup.optionalIntakeModelLabel')}
                  </span>
                  <input
                    type="text"
                    value={intakeModel}
                    onChange={(event) => setIntakeModel(event.target.value)}
                    placeholder={
                      preset === 'groq'
                        ? 'meta-llama/llama-4-scout-17b-16e-instruct'
                        : preset === 'openai'
                          ? 'gpt-4o'
                          : 'kimi-for-coding'
                    }
                    className="h-8 w-full rounded-md border border-border-muted bg-background px-2.5 text-foreground text-xs"
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="block text-foreground-muted">
                    {t('settings.cyberColleague.setup.optionalDoubaoLabel')}
                  </span>
                  <input
                    type="password"
                    value={doubaoKey}
                    onChange={(event) => setDoubaoKey(event.target.value)}
                    placeholder={t('settings.cyberColleague.setup.optionalDoubaoPlaceholder')}
                    className="h-8 w-full rounded-md border border-border-muted bg-background px-2.5 text-foreground text-xs"
                  />
                </label>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <Button variant="ghost" size="sm" onClick={onOpenProviders}>
                  <Settings2 className="size-3.5" />
                  {t('settings.cyberColleague.setup.openProviderSettings')}
                </Button>
                <Button
                  size="sm"
                  loading={saving}
                  disabled={busy || (!apiKey.trim() && !doubaoKey.trim())}
                  onClick={() => void handleSaveKeys()}>
                  {t('settings.cyberColleague.setup.saveApplyButton')}
                </Button>
              </div>
            </div>
          )}
        </section>
      )}

      {!hasActiveTask && (
        <section
          className="flex flex-wrap items-center justify-between gap-3 border-border-muted border-b pb-4"
          aria-label={t('settings.cyberColleague.sample.title')}>
          <div className="min-w-0 space-y-1">
            <div className="flex items-center gap-2 font-medium text-sm">
              <Sparkles className="size-4 shrink-0 text-primary" aria-hidden="true" />
              <span>{t('settings.cyberColleague.sample.title')}</span>
            </div>
            <p className="text-foreground-muted text-xs leading-5">
              {t('settings.cyberColleague.sample.description')}
            </p>
          </div>
          <Button variant="outline" size="sm" disabled={busy} onClick={() => void onLoadSample()}>
            {t('settings.cyberColleague.sample.loadButton')}
          </Button>
        </section>
      )}

      {sampleConflictPending && (
        <section
          className="space-y-3 border-border-muted border-b pb-4"
          aria-label={t('settings.cyberColleague.sample.decisionTitle')}>
          <div className="space-y-1">
            <div className="font-medium text-sm">{t('settings.cyberColleague.sample.decisionTitle')}</div>
            <p className="text-foreground-muted text-xs leading-5">
              {t('settings.cyberColleague.sample.decisionHint')}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" disabled={busy} onClick={() => void onResolveSample('hybrid')}>
              {t('settings.cyberColleague.sample.choiceHybrid')}
            </Button>
            <Button variant="outline" size="sm" disabled={busy} onClick={() => void onResolveSample('waiver')}>
              {t('settings.cyberColleague.sample.choiceWaiver')}
            </Button>
          </div>
        </section>
      )}

      {sampleArtifactPath && (
        <section
          className="flex flex-wrap items-center gap-2 border-border-muted border-b pb-4 text-xs"
          role="status">
          <FileCheck2 className="size-4 shrink-0 text-success" aria-hidden="true" />
          <span className="font-medium text-foreground">{t('settings.cyberColleague.sample.verifiedLabel')}</span>
          <code className="break-all text-foreground-muted">{sampleArtifactPath}</code>
        </section>
      )}
    </div>
  )
}

function StatusPill({ ok, text }: { ok: boolean; text: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {ok ? (
        <CheckCircle2 className="size-3.5 shrink-0 text-success" aria-hidden="true" />
      ) : (
        <AlertTriangle className="size-3.5 shrink-0 text-warning" aria-hidden="true" />
      )}
      <span className={ok ? 'text-foreground' : 'text-foreground-muted'}>{text}</span>
    </span>
  )
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : {}
}

function str(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}
