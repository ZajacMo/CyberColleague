import { Button } from '@cherrystudio/ui'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { LoaderCircle, Mic, MicOff, Monitor } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

import { startDoubaoVoice } from './DoubaoVoiceCapture'
import { createVoiceActivityDetector, type VoiceActivityDetector } from './VoiceActivityCapture'

type IntakeState = 'idle' | 'starting' | 'active' | 'finishing' | 'reviewing'
type FinishingStep = 'audio' | 'understanding' | 'questions' | 'complete'

type DesktopCaptureResponse = {
  captured?: boolean
  observation?: {
    items?: Array<{ metadata?: { capture_id?: string } }>
  }
}

type VoiceCaptureActivityResponse = {
  audio_level?: number
  error?: string
  has_detected_speech?: boolean
  segments?: unknown
  segments_ingested?: number
  segments_failed?: number
  segments_degraded?: number
  segments_processed?: number
  segments_understood?: number
  segments_total?: number
  pending_intake?: number
  speech_active?: boolean
}

type VoiceCaptureStartResponse = VoiceCaptureActivityResponse & {
  started?: boolean
}

type VoiceCaptureStopResponse = VoiceCaptureActivityResponse

export type IntakeFinalizeResponse = {
  checklist_ready?: boolean
  persisted?: boolean
  questions?: string[]
  remaining_questions?: number
  reply?: string
}

type VoiceActivity = {
  audioLevel: number
  heardSpeech: boolean
  speaking: boolean
}

type IntakeProgress = {
  degraded: number
  failed: number
  pending: number
  processed: number
  total: number
  understood: number
}

type CyberColleagueMeetingRoomProps = {
  disabled?: boolean
  onStart: () => Promise<boolean>
  onComplete: (response: IntakeFinalizeResponse) => Promise<void> | void
  onError: (message: string) => void
}

const EMPTY_VOICE_ACTIVITY: VoiceActivity = { audioLevel: 0, heardSpeech: false, speaking: false }
const EMPTY_INTAKE_PROGRESS: IntakeProgress = {
  degraded: 0,
  failed: 0,
  pending: 0,
  processed: 0,
  total: 0,
  understood: 0
}

export function CyberColleagueMeetingRoom({ disabled, onStart, onComplete, onError }: CyberColleagueMeetingRoomProps) {
  const { t } = useTranslation()
  const videoRef = useRef<HTMLVideoElement>(null)
  const displayStreamRef = useRef<MediaStream | null>(null)
  const microphoneStreamRef = useRef<MediaStream | null>(null)
  const startupRef = useRef<AbortController | null>(null)
  const voiceActivityDetectorRef = useRef<VoiceActivityDetector | null>(null)
  const voiceChunkQueueRef = useRef<Promise<void>>(Promise.resolve())
  const voiceChunkErrorRef = useRef<Error | null>(null)
  const voiceStartedRef = useRef(false)
  const voiceSegmentCountRef = useRef(0)
  const finishingRef = useRef(false)
  const captureBusyRef = useRef(false)
  const captureErrorReportedRef = useRef(false)
  const intakeStatusBusyRef = useRef(false)
  const latestCaptureIdRef = useRef('')
  const speechCaptureIdRef = useRef('')
  const finishIntakeRef = useRef<() => void>(() => undefined)
  const [state, setState] = useState<IntakeState>('idle')
  const [finishingStep, setFinishingStep] = useState<FinishingStep>('audio')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [voiceActivity, setVoiceActivity] = useState<VoiceActivity>(EMPTY_VOICE_ACTIVITY)
  const [voiceSegmentCount, setVoiceSegmentCount] = useState(0)
  const [latestTranscript, setLatestTranscript] = useState('')
  const [doubaoActive, setDoubaoActive] = useState(false)
  const [intakeProgress, setIntakeProgress] = useState<IntakeProgress>(EMPTY_INTAKE_PROGRESS)

  const applyIntakeProgress = useCallback((response?: VoiceCaptureActivityResponse) => {
    if (!response) return
    const total = Math.max(0, Number(response.segments_total || 0))
    const processed = Math.max(0, Number(response.segments_processed || 0))
    const understood = Math.max(
      0,
      Number(typeof response.segments_understood === 'number' ? response.segments_understood : processed)
    )
    const degraded = Math.max(0, Number(response.segments_degraded || 0))
    const failed = Math.max(0, Number(response.segments_failed || 0))
    const pending = Math.max(0, Number(response.pending_intake || 0))
    if (total > voiceSegmentCountRef.current) {
      voiceSegmentCountRef.current = total
      setVoiceSegmentCount(total)
    }
    setIntakeProgress((current) => ({
      degraded: Math.max(current.degraded, degraded),
      failed: Math.max(current.failed, failed),
      pending,
      processed: Math.max(current.processed, processed),
      total: Math.max(current.total, total),
      understood: Math.max(current.understood, understood)
    }))
  }, [])

  const applyVoiceActivity = useCallback(
    (response?: VoiceCaptureActivityResponse) => {
      if (!response) return
      const ingested = Math.max(0, Number(response.segments_ingested || 0))
      if (ingested > 0) {
        voiceSegmentCountRef.current += ingested
        setVoiceSegmentCount(voiceSegmentCountRef.current)
      }
      const segments = Array.isArray(response.segments)
        ? response.segments.filter(
            (segment): segment is string => typeof segment === 'string' && Boolean(segment.trim())
          )
        : []
      if (segments.length > 0) setLatestTranscript(segments.at(-1)?.trim() || '')
      setVoiceActivity((current) => ({
        audioLevel:
          typeof response.audio_level === 'number'
            ? Math.min(1, Math.max(0, response.audio_level))
            : current.audioLevel,
        heardSpeech: Boolean(response.has_detected_speech) || current.heardSpeech,
        speaking: Boolean(response.speech_active)
      }))
      applyIntakeProgress(response)
    },
    [applyIntakeProgress]
  )

  const refreshIntakeProgress = useCallback(async () => {
    if (intakeStatusBusyRef.current) return null
    intakeStatusBusyRef.current = true
    try {
      const response = (await window.api.cyberColleague.request(
        'intake_status',
        undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as VoiceCaptureActivityResponse
      applyIntakeProgress(response)
      return response
    } catch {
      return null
    } finally {
      intakeStatusBusyRef.current = false
    }
  }, [applyIntakeProgress])

  const waitForBackgroundUnderstanding = useCallback(async () => {
    const deadline = Date.now() + 8_000
    while (Date.now() < deadline) {
      const status = await refreshIntakeProgress()
      if (!status || Math.max(0, Number(status.pending_intake || 0)) === 0) return
      await delay(250)
    }
  }, [refreshIntakeProgress])

  const stopDisplayStream = useCallback(() => {
    const stream = displayStreamRef.current
    displayStreamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
    if (videoRef.current) videoRef.current.srcObject = null
  }, [])

  const stopMicrophoneStream = useCallback(() => {
    const stream = microphoneStreamRef.current
    microphoneStreamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
  }, [])

  const stopVoiceActivityDetector = useCallback(async () => {
    const detector = voiceActivityDetectorRef.current
    voiceActivityDetectorRef.current = null
    if (detector) await detector.stop()
  }, [])

  const queueAudioChunk = useCallback(
    (blob: Blob, captureId = latestCaptureIdRef.current) => {
      if (blob.size === 0) return
      voiceChunkQueueRef.current = voiceChunkQueueRef.current
        .then(async () => {
          const dataUrl = await blobToDataUrl(blob)
          const response = (await window.api.cyberColleague.request(
            'voice_capture_chunk',
            {
              data_url: dataUrl,
              mime_type: blob.type || 'audio/webm',
              ...(captureId ? { capture_id: captureId } : {})
            },
            CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
          )) as VoiceCaptureActivityResponse
          applyVoiceActivity(response)
        })
        .catch((error) => {
          voiceChunkErrorRef.current = error instanceof Error ? error : new Error(String(error))
        })
    },
    [applyVoiceActivity]
  )

  const captureDesktopFrame = useCallback(async () => {
    if (captureBusyRef.current) return false
    const video = videoRef.current
    if (!video || !displayStreamRef.current) return false
    captureBusyRef.current = true
    try {
      const frame = await captureSharedDesktopFrame(video)
      const response = (await window.api.cyberColleague.request(
        'desktop_frame_ingest',
        frame,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as DesktopCaptureResponse
      const capturedItem = response?.observation?.items?.at(-1)
      const captureId = capturedItem?.metadata?.capture_id
      if (typeof captureId === 'string' && captureId) latestCaptureIdRef.current = captureId
      captureErrorReportedRef.current = false
      return Boolean(response?.captured)
    } catch {
      if (!captureErrorReportedRef.current) {
        captureErrorReportedRef.current = true
        onError(t('settings.cyberColleague.desktopFailed'))
      }
      return false
    } finally {
      captureBusyRef.current = false
    }
  }, [onError, t])

  const finishIntake = useCallback(async () => {
    if (finishingRef.current || !voiceStartedRef.current) return
    finishingRef.current = true
    setState('finishing')
    setFinishingStep('audio')

    let finishingStep: 'voice' | 'model' = 'voice'
    try {
      // Silero's pause operation submits any valid unfinished phrase, so the
      // final words are queued before the bridge creates the visible reply.
      await stopVoiceActivityDetector()
      stopMicrophoneStream()
      await voiceChunkQueueRef.current
      if (voiceChunkErrorRef.current && voiceSegmentCountRef.current === 0) {
        throw voiceChunkErrorRef.current
      }
      const response = (await window.api.cyberColleague.request(
        'voice_capture_stop',
        { source: 'renderer' },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as VoiceCaptureStopResponse
      voiceStartedRef.current = false
      applyVoiceActivity(response)
      setFinishingStep('understanding')
      await waitForBackgroundUnderstanding()
      finishingStep = 'model'
      setFinishingStep('questions')
      const finalized = (await window.api.cyberColleague.request(
        'intake_finalize',
        undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as IntakeFinalizeResponse
      setFinishingStep('complete')
      setState(displayStreamRef.current ? 'reviewing' : 'idle')
      await onComplete(finalized || {})
    } catch (error) {
      stopDisplayStream()
      voiceStartedRef.current = false
      const message = normalizeMeetingError(error)
      onError(
        isModelConfigurationError(message)
          ? message
          : t(
              finishingStep === 'model'
                ? 'settings.cyberColleague.intakeFinalizeFailed'
                : 'settings.cyberColleague.voiceCaptureFailed'
            )
      )
    } finally {
      stopMicrophoneStream()
      finishingRef.current = false
      setState(displayStreamRef.current ? 'reviewing' : 'idle')
    }
  }, [
    applyVoiceActivity,
    onComplete,
    onError,
    stopDisplayStream,
    stopMicrophoneStream,
    stopVoiceActivityDetector,
    t,
    waitForBackgroundUnderstanding
  ])

  finishIntakeRef.current = () => {
    if (voiceStartedRef.current) void finishIntake()
    else {
      stopDisplayStream()
      setState('idle')
    }
  }

  const startIntake = useCallback(async () => {
    if (state !== 'idle' || !navigator.mediaDevices?.getDisplayMedia || !navigator.mediaDevices?.getUserMedia) {
      if (state === 'idle') onError(t('settings.cyberColleague.mediaUnavailable'))
      return
    }

    onError('')
    setElapsedSeconds(0)
    voiceSegmentCountRef.current = 0
    setVoiceSegmentCount(0)
    setLatestTranscript('')
    setDoubaoActive(false)
    setVoiceActivity(EMPTY_VOICE_ACTIVITY)
    setIntakeProgress(EMPTY_INTAKE_PROGRESS)
    setFinishingStep('audio')
    voiceChunkQueueRef.current = Promise.resolve()
    voiceChunkErrorRef.current = null
    captureErrorReportedRef.current = false
    latestCaptureIdRef.current = ''
    setState('starting')

    const startup = new AbortController()
    startupRef.current = startup

    let displayStream: MediaStream
    try {
      // Request capture before awaiting IPC, while the click still grants user activation.
      displayStream = await navigator.mediaDevices.getDisplayMedia({
        audio: false,
        video: { frameRate: 8, displaySurface: 'monitor' }
      })
      if (startup.signal.aborted) {
        displayStream.getTracks().forEach((track) => track.stop())
        return
      }
      displayStreamRef.current = displayStream
    } catch (error) {
      if (startup.signal.aborted) return
      const denied = mediaErrorName(error) === 'NotAllowedError'
      onError(
        t(denied ? 'settings.cyberColleague.mediaPermissionDenied' : 'settings.cyberColleague.mediaConnectionFailed')
      )
      setState('idle')
      return
    }

    let microphoneStream: MediaStream
    try {
      microphoneStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          autoGainControl: true,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        },
        video: false
      })
      if (startup.signal.aborted) {
        microphoneStream.getTracks().forEach((track) => track.stop())
        return
      }
      microphoneStreamRef.current = microphoneStream
      if (microphoneStream.getAudioTracks().length === 0) throw new Error('No microphone track')
    } catch (error) {
      if (startup.signal.aborted) return
      stopDisplayStream()
      stopMicrophoneStream()
      onError(
        t(
          isMediaPermissionError(error)
            ? 'settings.cyberColleague.microphonePermissionDenied'
            : 'settings.cyberColleague.microphoneConnectionFailed'
        )
      )
      setState('idle')
      return
    }

    try {
      const prepareIntake = async (transcriber?: 'doubao') => {
        if (!(await onStart()) || startup.signal.aborted) return false
        const voice = (await window.api.cyberColleague.request(
          'voice_capture_start',
          { source: 'renderer', ...(transcriber ? { transcriber } : {}) },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )) as VoiceCaptureStartResponse
        if (!voice?.started) throw new Error(voice?.error || 'Voice capture did not start')
        if (startup.signal.aborted) {
          await window.api.cyberColleague.request(
            'voice_capture_stop',
            { source: 'renderer' },
            CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
          )
          return false
        }
        applyVoiceActivity(voice)
        voiceStartedRef.current = true
        return true
      }
      const realtime = await startDoubaoVoice({
        stream: microphoneStream,
        signal: startup.signal,
        prepare: () => prepareIntake('doubao'),
        onActivity: (audioLevel) => setVoiceActivity((current) => ({ ...current, audioLevel })),
        onSpeechStart: () => setVoiceActivity((current) => ({ ...current, heardSpeech: true, speaking: true })),
        onTranscript: (text) => {
          setLatestTranscript(text)
          setVoiceActivity((current) => ({ ...current, heardSpeech: true, speaking: false }))
          if (isSpokenIntakeEnd(text)) finishIntakeRef.current()
        },
        onError: (message) => {
          onError(message)
          if (voiceStartedRef.current) finishIntakeRef.current()
        }
      })
      if (startup.signal.aborted) {
        await realtime?.stop()
        return
      }
      if (realtime === null || (!realtime && !(await prepareIntake()))) {
        if (startup.signal.aborted) return
        stopDisplayStream()
        stopMicrophoneStream()
        setState('idle')
        return
      }
      if (realtime) {
        voiceActivityDetectorRef.current = realtime
        setDoubaoActive(true)
      } else {
        const detector = await createVoiceActivityDetector({
          stream: microphoneStream,
          onActivity: (audioLevel) => {
            if (startup.signal.aborted) return
            const speaking = audioLevel >= 0.5
            setVoiceActivity((current) => ({
              audioLevel,
              heardSpeech: current.heardSpeech || speaking,
              speaking
            }))
          },
          onSpeechStart: () => {
            if (startup.signal.aborted) return
            speechCaptureIdRef.current = latestCaptureIdRef.current
            setVoiceActivity((current) => ({ ...current, heardSpeech: true, speaking: true }))
          },
          onSpeechEnd: (audio) => {
            if (startup.signal.aborted) return
            queueAudioChunk(audio, speechCaptureIdRef.current)
            speechCaptureIdRef.current = ''
          }
        })
        if (startup.signal.aborted) {
          await detector.stop()
          return
        }
        voiceActivityDetectorRef.current = detector
      }
      const displayTrack = displayStream.getVideoTracks()[0]
      if (displayTrack?.readyState === 'ended') throw new Error('Desktop sharing ended during startup')
      displayTrack?.addEventListener('ended', () => finishIntakeRef.current(), { once: true })
      setState('active')
    } catch (error) {
      if (startup.signal.aborted) return
      startup.abort()
      stopDisplayStream()
      stopMicrophoneStream()
      void stopVoiceActivityDetector().catch(() => undefined)
      if (voiceStartedRef.current) {
        voiceStartedRef.current = false
        void window.api.cyberColleague
          .request('voice_capture_stop', { source: 'renderer' }, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
          .catch(() => undefined)
      }
      const message = normalizeMeetingError(error)
      onError(message.includes('豆包') ? message : t('settings.cyberColleague.voiceCaptureFailed'))
      setState('idle')
    }
  }, [
    applyVoiceActivity,
    onError,
    onStart,
    queueAudioChunk,
    state,
    stopDisplayStream,
    stopMicrophoneStream,
    stopVoiceActivityDetector,
    t
  ])

  useEffect(() => {
    if (state !== 'active' && state !== 'reviewing') return
    const video = videoRef.current
    const stream = displayStreamRef.current
    if (video && stream) video.srcObject = stream

    const initialCapture = window.setTimeout(() => void captureDesktopFrame(), 350)
    const captureInterval = window.setInterval(() => void captureDesktopFrame(), 4000)
    const clockInterval = window.setInterval(() => setElapsedSeconds((value) => value + 1), 1000)
    return () => {
      window.clearTimeout(initialCapture)
      window.clearInterval(captureInterval)
      window.clearInterval(clockInterval)
    }
  }, [captureDesktopFrame, state])

  useEffect(() => {
    if (state !== 'active') return
    const interval = window.setInterval(() => void refreshIntakeProgress(), 1000)
    return () => window.clearInterval(interval)
  }, [refreshIntakeProgress, state])

  useEffect(
    () => () => {
      startupRef.current?.abort()
      stopDisplayStream()
      void stopVoiceActivityDetector().catch(() => undefined)
      stopMicrophoneStream()
      if (voiceStartedRef.current) {
        voiceStartedRef.current = false
        void window.api.cyberColleague
          .request('voice_capture_stop', { source: 'renderer' }, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
          .catch(() => undefined)
      }
    },
    [stopDisplayStream, stopMicrophoneStream, stopVoiceActivityDetector]
  )

  const microphoneStatus =
    state !== 'active'
      ? ''
      : voiceActivity.speaking
        ? t('settings.cyberColleague.microphoneHearing')
        : voiceActivity.heardSpeech
          ? t('settings.cyberColleague.microphonePaused')
          : elapsedSeconds >= 3
            ? t('settings.cyberColleague.microphoneNoSignal')
            : t('settings.cyberColleague.microphoneListening')
  const activeMeterBars = Math.min(5, Math.max(voiceActivity.speaking ? 1 : 0, Math.ceil(voiceActivity.audioLevel * 5)))
  const progressTotal = Math.max(voiceSegmentCount, intakeProgress.total)
  const progressProcessed = Math.min(progressTotal, intakeProgress.processed)
  const deferredSegments = Math.min(progressTotal, intakeProgress.degraded + intakeProgress.failed)
  const processingPercent = progressTotal > 0 ? Math.round((progressProcessed / progressTotal) * 100) : 0
  const finishingPercent =
    finishingStep === 'audio'
      ? 15
      : finishingStep === 'understanding'
        ? 25 + Math.round(processingPercent * 0.4)
        : finishingStep === 'questions'
          ? 82
          : 100
  const finishingLabel =
    finishingStep === 'audio'
      ? t('settings.cyberColleague.intakeFinalizingAudio')
      : finishingStep === 'understanding'
        ? t('settings.cyberColleague.intakeWaitingUnderstanding', { pending: intakeProgress.pending })
        : finishingStep === 'questions'
          ? t('settings.cyberColleague.intakePreparingQuestions')
          : t('settings.cyberColleague.intakeReplyReady')

  return (
    <>
      {state === 'idle' && (
        <Button size="sm" onClick={() => void startIntake()} disabled={disabled}>
          <Monitor />
          {t('settings.cyberColleague.startIntake')}
        </Button>
      )}

      {state !== 'idle' &&
        createPortal(
          <section
            className="fixed right-4 bottom-4 z-50 w-[min(21rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-border bg-card shadow-2xl"
            aria-label={t('settings.cyberColleague.intakeWindowTitle')}>
            <div className="flex items-center gap-3 border-border-muted border-b px-4 py-3">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-success-bg text-success">
                {state === 'active' || state === 'reviewing' ? (
                  <Mic
                    className={`size-4 ${voiceActivity.speaking ? 'motion-safe:animate-pulse' : ''}`}
                    aria-hidden="true"
                  />
                ) : (
                  <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
                )}
              </span>
              <div className="min-w-0">
                <h2 className="font-medium text-foreground text-sm">
                  {t('settings.cyberColleague.intakeWindowTitle')}
                </h2>
                <p className="mt-0.5 truncate text-foreground-muted text-xs" role="status">
                  {state === 'starting'
                    ? t('settings.cyberColleague.intakeStarting')
                    : state === 'reviewing'
                      ? t('settings.cyberColleague.videoConnected')
                      : state === 'finishing'
                        ? finishingLabel
                        : t(
                            doubaoActive
                              ? 'settings.cyberColleague.doubaoIntakeActive'
                              : 'settings.cyberColleague.intakeActive',
                            { duration: formatDuration(elapsedSeconds) }
                          )}
                </p>
              </div>
            </div>

            <div className="p-3">
              <div className="relative aspect-video overflow-hidden rounded-xl bg-muted">
                <video
                  ref={videoRef}
                  autoPlay
                  muted
                  playsInline
                  className={`h-full w-full object-contain ${state === 'active' || state === 'reviewing' ? '' : 'invisible'}`}
                  aria-label={t('settings.cyberColleague.sharedDesktop')}
                />
                {state !== 'active' && state !== 'reviewing' && (
                  <div className="absolute inset-0 flex items-center justify-center text-foreground-muted">
                    <LoaderCircle className="size-6 animate-spin" aria-hidden="true" />
                  </div>
                )}
                {(state === 'active' || state === 'reviewing') && (
                  <span className="absolute bottom-2 left-2 rounded-md bg-popover/95 px-2 py-1 text-[11px] text-foreground shadow-sm">
                    {t('settings.cyberColleague.intakeScreenReading')}
                  </span>
                )}
              </div>
              {state === 'active' && (
                <div className="flex items-center gap-3 px-1 pt-3" role="status" aria-live="polite">
                  <span
                    className={`flex size-8 shrink-0 items-center justify-center rounded-full ${
                      voiceActivity.speaking ? 'bg-success-bg text-success' : 'bg-muted text-foreground-muted'
                    }`}>
                    <Mic className="size-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-foreground text-xs">{microphoneStatus}</p>
                    <p className="mt-0.5 text-[11px] text-foreground-muted">
                      {t('settings.cyberColleague.voiceSegmentsCollected', { count: voiceSegmentCount })}
                    </p>
                  </div>
                  <div
                    className="flex h-5 items-center gap-1"
                    aria-label={t('settings.cyberColleague.microphoneLevel')}>
                    {[6, 10, 16, 10, 6].map((height, index) => (
                      <span
                        key={`${height}-${index}`}
                        className={`w-1 rounded-full transition-colors duration-150 ${
                          index < activeMeterBars ? 'bg-success' : 'bg-border'
                        }`}
                        style={{ height }}
                      />
                    ))}
                  </div>
                </div>
              )}
              {state === 'active' && latestTranscript && (
                <p className="truncate px-1 pt-2 text-[11px] text-foreground-muted">
                  {t('settings.cyberColleague.voiceLatestTranscript', { text: latestTranscript })}
                </p>
              )}
              {state === 'active' && progressTotal > 0 && (
                <div className="px-1 pt-3" role="status" aria-live="polite">
                  <div className="flex items-center justify-between gap-3 text-[11px] text-foreground-muted">
                    <span>
                      {intakeProgress.pending > 0
                        ? t('settings.cyberColleague.intakeUnderstandingActive', {
                            processed: progressProcessed,
                            total: progressTotal
                          })
                        : deferredSegments > 0
                          ? t('settings.cyberColleague.intakeUnderstandingDegraded', {
                              degraded: deferredSegments,
                              processed: progressProcessed,
                              total: progressTotal
                            })
                          : t('settings.cyberColleague.intakeUnderstandingCaughtUp', { total: progressTotal })}
                    </span>
                    <span>{processingPercent}%</span>
                  </div>
                  <ProgressBar value={processingPercent} label={t('settings.cyberColleague.intakeUnderstanding')} />
                </div>
              )}
              {state === 'finishing' && (
                <div className="px-1 pt-3" role="status" aria-live="polite">
                  <div className="flex items-center justify-between gap-3 text-[11px] text-foreground-muted">
                    <span>{finishingLabel}</span>
                    <span>{finishingPercent}%</span>
                  </div>
                  <ProgressBar value={finishingPercent} label={finishingLabel} />
                </div>
              )}
              <p className="px-1 pt-3 text-foreground-muted text-xs leading-5">
                {t('settings.cyberColleague.intakeGuide')}
              </p>
            </div>

            <div className="border-border-muted border-t p-3">
              <Button
                variant={state === 'active' ? 'destructive' : 'secondary'}
                className="w-full"
                onClick={() => {
                  if (state === 'reviewing') {
                    stopDisplayStream()
                    setState('idle')
                  } else void finishIntake()
                }}
                disabled={state !== 'active' && state !== 'reviewing'}
                loading={state === 'finishing'}>
                <MicOff />
                {t(
                  state === 'finishing'
                    ? 'settings.cyberColleague.intakeFinishing'
                    : state === 'reviewing'
                      ? 'settings.cyberColleague.stopVideoConversation'
                      : 'settings.cyberColleague.stopIntake'
                )}
              </Button>
            </div>
          </section>,
          document.body
        )}
    </>
  )
}

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () =>
      typeof reader.result === 'string' ? resolve(reader.result) : reject(new Error('Microphone chunk encoding failed'))
    reader.onerror = () => reject(reader.error || new Error('Microphone chunk encoding failed'))
    reader.readAsDataURL(blob)
  })
}

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}

function ProgressBar({ label, value }: { label: string; value: number }) {
  const normalized = Math.min(100, Math.max(0, value))
  return (
    <div
      className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted"
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={normalized}>
      <div
        className="h-full rounded-full bg-success transition-[width] duration-300"
        style={{ width: `${normalized}%` }}
      />
    </div>
  )
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds))
}

async function captureSharedDesktopFrame(video: HTMLVideoElement): Promise<{
  data_url: string
  width: number
  height: number
}> {
  await waitForVideoFrame(video)
  const largestDimension = Math.max(video.videoWidth, video.videoHeight)
  const scale = Math.min(1, 2560 / largestDimension)
  const width = Math.max(1, Math.round(video.videoWidth * scale))
  const height = Math.max(1, Math.round(video.videoHeight * scale))
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d', { alpha: false })
  if (!context) throw new Error('Desktop frame canvas is unavailable')
  context.drawImage(video, 0, 0, width, height)
  const dataUrl = canvas.toDataURL('image/jpeg', 0.82)
  if (!dataUrl.startsWith('data:image/jpeg;base64,')) throw new Error('Desktop frame encoding failed')
  return { data_url: dataUrl, width, height }
}

function waitForVideoFrame(video: HTMLVideoElement): Promise<void> {
  if (video.videoWidth > 0 && video.videoHeight > 0) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const timeout = window.setTimeout(() => {
      cleanup()
      reject(new Error('Shared desktop did not produce a visible frame'))
    }, 5000)
    const onLoaded = () => {
      if (video.videoWidth <= 0 || video.videoHeight <= 0) return
      cleanup()
      resolve()
    }
    const onError = () => {
      cleanup()
      reject(new Error('Shared desktop video failed to load'))
    }
    const cleanup = () => {
      window.clearTimeout(timeout)
      video.removeEventListener('loadeddata', onLoaded)
      video.removeEventListener('resize', onLoaded)
      video.removeEventListener('error', onError)
    }
    video.addEventListener('loadeddata', onLoaded)
    video.addEventListener('resize', onLoaded)
    video.addEventListener('error', onError)
  })
}

function isSpokenIntakeEnd(text: string): boolean {
  const normalized = text.replace(/[\s\p{P}]/gu, '')
  return /^(?:好|好了|那)?(?:先到这里|结束信息摄取)$/.test(normalized)
}

function mediaErrorName(error: unknown): string {
  return error instanceof DOMException || error instanceof Error ? error.name : ''
}

function isMediaPermissionError(error: unknown): boolean {
  return ['NotAllowedError', 'PermissionDeniedError', 'SecurityError'].includes(mediaErrorName(error))
}

function normalizeMeetingError(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error)
  return message.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, '')
}

function isModelConfigurationError(message: string): boolean {
  return /模型服务|可用于自动执行的模型|model.+(?:available|configured|enabled)/i.test(message)
}
