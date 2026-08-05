import { Button } from '@cherrystudio/ui'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { LoaderCircle, Mic, MicOff } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

type IntakeState = 'idle' | 'starting' | 'active' | 'finishing'

type DesktopCaptureResponse = {
  captured?: boolean
}

type VoiceCaptureStartResponse = {
  started?: boolean
}

type VoiceCaptureStopResponse = {
  transcript?: string
}

type CyberColleagueMeetingRoomProps = {
  disabled?: boolean
  onComplete: (transcript: string) => Promise<void> | void
  onError: (message: string) => void
}

export function CyberColleagueMeetingRoom({ disabled, onComplete, onError }: CyberColleagueMeetingRoomProps) {
  const { t } = useTranslation()
  const videoRef = useRef<HTMLVideoElement>(null)
  const displayStreamRef = useRef<MediaStream | null>(null)
  const voiceStartedRef = useRef(false)
  const finishingRef = useRef(false)
  const captureBusyRef = useRef(false)
  const finishIntakeRef = useRef<() => void>(() => undefined)
  const [state, setState] = useState<IntakeState>('idle')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)

  const stopDisplayStream = useCallback(() => {
    const stream = displayStreamRef.current
    displayStreamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
    if (videoRef.current) videoRef.current.srcObject = null
  }, [])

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
      return Boolean(response?.captured)
    } catch {
      return false
    } finally {
      captureBusyRef.current = false
    }
  }, [])

  const finishIntake = useCallback(async () => {
    if (finishingRef.current || !voiceStartedRef.current) return
    finishingRef.current = true
    setState('finishing')

    await captureDesktopFrame()
    stopDisplayStream()

    try {
      const response = (await window.api.cyberColleague.request(
        'voice_capture_stop',
        undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as VoiceCaptureStopResponse
      voiceStartedRef.current = false
      const transcript = String(response?.transcript || '').trim()
      if (!transcript) {
        onError(t('settings.cyberColleague.voiceTranscriptEmpty'))
      } else {
        await onComplete(transcript)
      }
    } catch {
      voiceStartedRef.current = false
      onError(t('settings.cyberColleague.voiceCaptureFailed'))
    } finally {
      finishingRef.current = false
      setElapsedSeconds(0)
      setState('idle')
    }
  }, [captureDesktopFrame, onComplete, onError, stopDisplayStream, t])

  finishIntakeRef.current = () => void finishIntake()

  const startIntake = useCallback(async () => {
    if (state !== 'idle' || !navigator.mediaDevices?.getDisplayMedia || !navigator.mediaDevices?.getUserMedia) {
      if (state === 'idle') onError(t('settings.cyberColleague.mediaUnavailable'))
      return
    }

    onError('')
    setElapsedSeconds(0)
    setState('starting')

    const displayRequest = navigator.mediaDevices.getDisplayMedia({
      audio: false,
      video: { frameRate: 8, displaySurface: 'monitor' }
    })
    const microphonePermissionRequest = navigator.mediaDevices.getUserMedia({ audio: true, video: false })
    const [displayResult, microphoneResult] = await Promise.allSettled([displayRequest, microphonePermissionRequest])

    if (microphoneResult.status === 'fulfilled') {
      microphoneResult.value.getTracks().forEach((track) => track.stop())
    }

    if (displayResult.status === 'rejected' || microphoneResult.status === 'rejected') {
      if (displayResult.status === 'fulfilled') displayResult.value.getTracks().forEach((track) => track.stop())
      const denied =
        (displayResult.status === 'rejected' && mediaErrorName(displayResult.reason) === 'NotAllowedError') ||
        (microphoneResult.status === 'rejected' && mediaErrorName(microphoneResult.reason) === 'NotAllowedError')
      onError(
        t(denied ? 'settings.cyberColleague.mediaPermissionDenied' : 'settings.cyberColleague.mediaConnectionFailed')
      )
      setState('idle')
      return
    }

    try {
      const voice = (await window.api.cyberColleague.request(
        'voice_capture_start',
        undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as VoiceCaptureStartResponse
      if (!voice?.started) throw new Error('Voice capture did not start')

      voiceStartedRef.current = true
      displayStreamRef.current = displayResult.value
      const displayTrack = displayResult.value.getVideoTracks()[0]
      displayTrack?.addEventListener('ended', () => finishIntakeRef.current(), { once: true })
      setState('active')
    } catch {
      displayResult.value.getTracks().forEach((track) => track.stop())
      onError(t('settings.cyberColleague.voiceCaptureFailed'))
      setState('idle')
    }
  }, [onError, state, t])

  useEffect(() => {
    if (state !== 'active') return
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

  useEffect(
    () => () => {
      stopDisplayStream()
      if (voiceStartedRef.current) {
        voiceStartedRef.current = false
        void window.api.cyberColleague.request('voice_capture_stop', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      }
    },
    [stopDisplayStream]
  )

  return (
    <>
      {state === 'idle' && (
        <Button size="sm" onClick={() => void startIntake()} disabled={disabled}>
          <Mic />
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
                {state === 'active' ? (
                  <Mic className="size-4 motion-safe:animate-pulse" aria-hidden="true" />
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
                    : state === 'finishing'
                      ? t('settings.cyberColleague.intakeFinishing')
                      : t('settings.cyberColleague.intakeActive', { duration: formatDuration(elapsedSeconds) })}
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
                  className={`h-full w-full object-contain ${state === 'active' ? '' : 'invisible'}`}
                  aria-label={t('settings.cyberColleague.sharedDesktop')}
                />
                {state !== 'active' && (
                  <div className="absolute inset-0 flex items-center justify-center text-foreground-muted">
                    <LoaderCircle className="size-6 animate-spin" aria-hidden="true" />
                  </div>
                )}
                {state === 'active' && (
                  <span className="absolute bottom-2 left-2 rounded-md bg-popover/95 px-2 py-1 text-[11px] text-foreground shadow-sm">
                    {t('settings.cyberColleague.intakeScreenReading')}
                  </span>
                )}
              </div>
              <p className="px-1 pt-3 text-foreground-muted text-xs leading-5">
                {t('settings.cyberColleague.intakeGuide')}
              </p>
            </div>

            <div className="border-border-muted border-t p-3">
              <Button
                variant={state === 'active' ? 'destructive' : 'secondary'}
                className="w-full"
                onClick={() => void finishIntake()}
                disabled={state !== 'active'}
                loading={state === 'finishing'}>
                <MicOff />
                {t(
                  state === 'finishing'
                    ? 'settings.cyberColleague.intakeFinishing'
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

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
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

function mediaErrorName(error: unknown): string {
  return error instanceof DOMException || error instanceof Error ? error.name : ''
}
