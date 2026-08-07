import { Button } from '@cherrystudio/ui'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { LoaderCircle, Mic, MicOff } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

type IntakeState = 'idle' | 'starting' | 'active' | 'finishing'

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
  speech_active?: boolean
}

type VoiceCaptureStartResponse = VoiceCaptureActivityResponse & {
  started?: boolean
}

type VoiceCaptureStopResponse = VoiceCaptureActivityResponse

type VoiceActivity = {
  audioLevel: number
  heardSpeech: boolean
  speaking: boolean
}

type CyberColleagueMeetingRoomProps = {
  disabled?: boolean
  onComplete: () => Promise<void> | void
  onError: (message: string) => void
}

const AUDIO_CHUNK_INTERVAL_MS = 5_000
const EMPTY_VOICE_ACTIVITY: VoiceActivity = { audioLevel: 0, heardSpeech: false, speaking: false }

export function CyberColleagueMeetingRoom({ disabled, onComplete, onError }: CyberColleagueMeetingRoomProps) {
  const { t } = useTranslation()
  const videoRef = useRef<HTMLVideoElement>(null)
  const displayStreamRef = useRef<MediaStream | null>(null)
  const microphoneStreamRef = useRef<MediaStream | null>(null)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const fullSessionRecorderRef = useRef<MediaRecorder | null>(null)
  const fullSessionAudioRef = useRef<Blob | null>(null)
  const audioChunkIntervalRef = useRef<number | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const audioLevelIntervalRef = useRef<number | null>(null)
  const voiceChunkQueueRef = useRef<Promise<void>>(Promise.resolve())
  const voiceChunkErrorRef = useRef<Error | null>(null)
  const voiceStartedRef = useRef(false)
  const voiceSegmentCountRef = useRef(0)
  const finishingRef = useRef(false)
  const captureBusyRef = useRef(false)
  const captureErrorReportedRef = useRef(false)
  const latestCaptureIdRef = useRef('')
  const finishIntakeRef = useRef<() => void>(() => undefined)
  const [state, setState] = useState<IntakeState>('idle')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [voiceActivity, setVoiceActivity] = useState<VoiceActivity>(EMPTY_VOICE_ACTIVITY)
  const [voiceSegmentCount, setVoiceSegmentCount] = useState(0)
  const [latestTranscript, setLatestTranscript] = useState('')

  const applyVoiceActivity = useCallback((response?: VoiceCaptureActivityResponse) => {
    if (!response) return
    const ingested = Math.max(0, Number(response.segments_ingested || 0))
    if (ingested > 0) {
      voiceSegmentCountRef.current += ingested
      setVoiceSegmentCount(voiceSegmentCountRef.current)
    }
    const segments = Array.isArray(response.segments)
      ? response.segments.filter((segment): segment is string => typeof segment === 'string' && Boolean(segment.trim()))
      : []
    if (segments.length > 0) setLatestTranscript(segments.at(-1)?.trim() || '')
    setVoiceActivity((current) => ({
      audioLevel:
        typeof response.audio_level === 'number' ? Math.min(1, Math.max(0, response.audio_level)) : current.audioLevel,
      heardSpeech: Boolean(response.has_detected_speech) || current.heardSpeech,
      speaking: Boolean(response.speech_active)
    }))
  }, [])

  const stopDisplayStream = useCallback(() => {
    const stream = displayStreamRef.current
    displayStreamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
    if (videoRef.current) videoRef.current.srcObject = null
  }, [])

  const stopMicrophoneStream = useCallback(() => {
    if (audioChunkIntervalRef.current !== null) {
      window.clearInterval(audioChunkIntervalRef.current)
      audioChunkIntervalRef.current = null
    }
    if (audioLevelIntervalRef.current !== null) {
      window.clearInterval(audioLevelIntervalRef.current)
      audioLevelIntervalRef.current = null
    }
    const audioContext = audioContextRef.current
    audioContextRef.current = null
    if (audioContext && audioContext.state !== 'closed') void audioContext.close()
    const stream = microphoneStreamRef.current
    microphoneStreamRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
  }, [])

  const startMicrophoneMeter = useCallback((stream: MediaStream) => {
    const AudioContextConstructor =
      window.AudioContext || (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioContextConstructor) return
    const context = new AudioContextConstructor()
    const analyser = context.createAnalyser()
    analyser.fftSize = 256
    context.createMediaStreamSource(stream).connect(analyser)
    const levels = new Uint8Array(analyser.fftSize)
    audioContextRef.current = context
    void context.resume()
    audioLevelIntervalRef.current = window.setInterval(() => {
      analyser.getByteTimeDomainData(levels)
      let sum = 0
      for (const value of levels) {
        const centered = (value - 128) / 128
        sum += centered * centered
      }
      const level = Math.min(1, Math.sqrt(sum / levels.length) * 5)
      const speaking = level >= 0.06
      setVoiceActivity((current) => ({
        audioLevel: level,
        heardSpeech: current.heardSpeech || speaking,
        speaking
      }))
    }, 120)
  }, [])

  const queueAudioChunk = useCallback(
    (blob: Blob) => {
      if (blob.size === 0) return
      const captureId = latestCaptureIdRef.current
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

  const stopAudioRecorder = useCallback(async () => {
    if (audioChunkIntervalRef.current !== null) {
      window.clearInterval(audioChunkIntervalRef.current)
      audioChunkIntervalRef.current = null
    }
    const recorder = mediaRecorderRef.current
    mediaRecorderRef.current = null
    if (recorder?.state === 'recording') {
      await new Promise<void>((resolve) => {
        recorder.addEventListener('stop', () => resolve(), { once: true })
        recorder.stop()
      })
    }
    await voiceChunkQueueRef.current
  }, [])

  const stopFullSessionRecorder = useCallback(async () => {
    const recorder = fullSessionRecorderRef.current
    fullSessionRecorderRef.current = null
    if (recorder?.state === 'recording') {
      await new Promise<void>((resolve) => {
        recorder.addEventListener('stop', () => resolve(), { once: true })
        recorder.stop()
      })
    }
    return fullSessionAudioRef.current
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
    stopDisplayStream()

    let finishingStep: 'voice' | 'model' = 'voice'
    try {
      // Stop the browser-owned recorder first so its last partial sentence is
      // queued before the bridge creates the final intake reply.
      await stopAudioRecorder()
      const fullSessionAudio = await stopFullSessionRecorder()
      if (voiceSegmentCountRef.current === 0 && fullSessionAudio?.size) {
        // Short rolling chunks are useful for live understanding, but some
        // microphone/codec combinations only produce a reliable WebM after
        // the recorder closes. Retry once with the continuous session audio.
        voiceChunkErrorRef.current = null
        queueAudioChunk(fullSessionAudio)
        await voiceChunkQueueRef.current
      }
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
      finishingStep = 'model'
      await window.api.cyberColleague.request('intake_finalize', undefined, CYBERCOLLEAGUE_DESKTOP_SESSION_KEY)
      await onComplete()
    } catch (error) {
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
      stopDisplayStream()
      stopMicrophoneStream()
      finishingRef.current = false
      setElapsedSeconds(0)
      setState('idle')
    }
  }, [
    applyVoiceActivity,
    onComplete,
    onError,
    queueAudioChunk,
    stopAudioRecorder,
    stopDisplayStream,
    stopFullSessionRecorder,
    stopMicrophoneStream,
    t
  ])

  finishIntakeRef.current = () => void finishIntake()

  const startIntake = useCallback(async () => {
    if (
      state !== 'idle' ||
      !navigator.mediaDevices?.getDisplayMedia ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === 'undefined'
    ) {
      if (state === 'idle') onError(t('settings.cyberColleague.mediaUnavailable'))
      return
    }

    onError('')
    setElapsedSeconds(0)
    voiceSegmentCountRef.current = 0
    setVoiceSegmentCount(0)
    setLatestTranscript('')
    setVoiceActivity(EMPTY_VOICE_ACTIVITY)
    voiceChunkQueueRef.current = Promise.resolve()
    voiceChunkErrorRef.current = null
    fullSessionAudioRef.current = null
    captureErrorReportedRef.current = false
    latestCaptureIdRef.current = ''
    setState('starting')

    let displayStream: MediaStream
    try {
      displayStream = await navigator.mediaDevices.getDisplayMedia({
        audio: false,
        video: { frameRate: 8, displaySurface: 'monitor' }
      })
    } catch (error) {
      const denied = mediaErrorName(error) === 'NotAllowedError'
      onError(
        t(denied ? 'settings.cyberColleague.mediaPermissionDenied' : 'settings.cyberColleague.mediaConnectionFailed')
      )
      setState('idle')
      return
    }

    let microphoneStream: MediaStream
    let microphoneRecorder: MediaRecorder
    let fullSessionRecorder: MediaRecorder | null = null
    try {
      microphoneStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false })
      if (microphoneStream.getAudioTracks().length === 0) throw new Error('No microphone track')
      microphoneStreamRef.current = microphoneStream
      startMicrophoneMeter(microphoneStream)
      microphoneRecorder = createMicrophoneRecorder(microphoneStream)
      try {
        fullSessionRecorder = createMicrophoneRecorder(microphoneStream)
        fullSessionRecorder.addEventListener('dataavailable', (event) => {
          const data = (event as BlobEvent).data
          if (data?.size) fullSessionAudioRef.current = data
        })
        fullSessionRecorderRef.current = fullSessionRecorder
        fullSessionRecorder.start()
      } catch {
        // The rolling recorder remains usable on platforms that reject a
        // second encoder for the same microphone stream.
        fullSessionRecorderRef.current = null
      }
    } catch (error) {
      displayStream.getTracks().forEach((track) => track.stop())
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
      const voice = (await window.api.cyberColleague.request(
        'voice_capture_start',
        { source: 'renderer' },
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as VoiceCaptureStartResponse
      if (!voice?.started) throw new Error(voice?.error || 'Voice capture did not start')
      applyVoiceActivity(voice)

      voiceStartedRef.current = true
      microphoneRecorder.addEventListener('dataavailable', (event) => {
        const data = (event as BlobEvent).data
        if (data) queueAudioChunk(data)
      })
      mediaRecorderRef.current = microphoneRecorder
      microphoneRecorder.start()
      audioChunkIntervalRef.current = window.setInterval(() => {
        const currentRecorder = mediaRecorderRef.current
        if (!currentRecorder || currentRecorder.state !== 'recording') return
        currentRecorder.stop()
        const nextRecorder = createMicrophoneRecorder(microphoneStream)
        nextRecorder.addEventListener('dataavailable', (event) => {
          const data = (event as BlobEvent).data
          if (data) queueAudioChunk(data)
        })
        mediaRecorderRef.current = nextRecorder
        nextRecorder.start()
      }, AUDIO_CHUNK_INTERVAL_MS)
      displayStreamRef.current = displayStream
      const displayTrack = displayStream.getVideoTracks()[0]
      displayTrack?.addEventListener('ended', () => finishIntakeRef.current(), { once: true })
      setState('active')
    } catch {
      displayStream.getTracks().forEach((track) => track.stop())
      const recorder = mediaRecorderRef.current
      mediaRecorderRef.current = null
      if (recorder?.state === 'recording') recorder.stop()
      const fullRecorder = fullSessionRecorderRef.current
      fullSessionRecorderRef.current = null
      if (fullRecorder?.state === 'recording') fullRecorder.stop()
      stopMicrophoneStream()
      onError(t('settings.cyberColleague.voiceCaptureFailed'))
      setState('idle')
    }
  }, [applyVoiceActivity, onError, queueAudioChunk, startMicrophoneMeter, state, stopMicrophoneStream, t])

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
      const recorder = mediaRecorderRef.current
      mediaRecorderRef.current = null
      if (recorder?.state === 'recording') recorder.stop()
      const fullRecorder = fullSessionRecorderRef.current
      fullSessionRecorderRef.current = null
      if (fullRecorder?.state === 'recording') fullRecorder.stop()
      stopMicrophoneStream()
      if (voiceStartedRef.current) {
        voiceStartedRef.current = false
        void window.api.cyberColleague.request(
          'voice_capture_stop',
          { source: 'renderer' },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )
      }
    },
    [stopDisplayStream, stopMicrophoneStream]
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

function createMicrophoneRecorder(stream: MediaStream): MediaRecorder {
  const preferredTypes = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4']
  const mimeType = preferredTypes.find((candidate) => MediaRecorder.isTypeSupported(candidate))
  return mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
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
