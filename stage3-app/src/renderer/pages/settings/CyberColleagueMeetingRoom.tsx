import { Badge, Button } from '@cherrystudio/ui'
import { AppLogo } from '@renderer/config/env'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import {
  CheckCircle2,
  Maximize2,
  Mic,
  MicOff,
  Minus,
  MonitorUp,
  PhoneOff,
  Radio,
  ScreenShare,
  ScreenShareOff,
  Volume2,
  VolumeX
} from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

import { ConversationComposer, ConversationThread, type ConversationTurn } from './CyberColleagueConversation'

type SpeechRecognitionEventLike = {
  resultIndex: number
  results: ArrayLike<{
    isFinal: boolean
    0: { transcript: string }
  }>
}

type SpeechRecognitionLike = {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: SpeechRecognitionEventLike) => void) | null
  onend: (() => void) | null
  onerror: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

type DesktopCaptureResponse = {
  captured?: boolean
  capture?: {
    width?: number
    height?: number
  }
}

type CyberColleagueMeetingRoomProps = {
  turns: ConversationTurn[]
  streamingReply: string
  input: string
  onInputChange: (value: string) => void
  onSend: (message?: string) => void
  sending: boolean
  onClose: () => void
}

export function CyberColleagueMeetingRoom({
  turns,
  streamingReply,
  input,
  onInputChange,
  onSend,
  sending,
  onClose
}: CyberColleagueMeetingRoomProps) {
  const { t, i18n } = useTranslation()
  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const displayStreamRef = useRef<MediaStream | null>(null)
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const audioFrameRef = useRef<number | null>(null)
  const voiceSendTimerRef = useRef<number | null>(null)
  const inputRef = useRef(input)
  const spokenTurnCountRef = useRef(turns.length)
  const [status, setStatus] = useState<'active' | 'connecting' | 'error'>('connecting')
  const [deviceError, setDeviceError] = useState('')
  const [muted, setMuted] = useState(false)
  const [screenOff, setScreenOff] = useState(false)
  const [speakerOn, setSpeakerOn] = useState(true)
  const [listening, setListening] = useState(false)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [minimized, setMinimized] = useState(false)
  const [micLevel, setMicLevel] = useState(0)
  const [microphoneConnected, setMicrophoneConnected] = useState(false)
  const [desktopStatus, setDesktopStatus] = useState<'idle' | 'checking' | 'success' | 'error'>('idle')
  const [desktopSize, setDesktopSize] = useState('')

  useEffect(() => {
    inputRef.current = input
  }, [input])

  useEffect(() => {
    if (turns.length <= spokenTurnCountRef.current) return
    const newTurns = turns.slice(spokenTurnCountRef.current)
    spokenTurnCountRef.current = turns.length
    const reply = [...newTurns].reverse().find((turn) => turn.role === 'assistant')
    if (!speakerOn || !reply?.content || !window.speechSynthesis || typeof SpeechSynthesisUtterance === 'undefined') {
      return
    }
    const utterance = new SpeechSynthesisUtterance(reply.content)
    utterance.lang = i18n?.language?.startsWith('zh') ? 'zh-CN' : 'en-US'
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(utterance)
  }, [i18n?.language, speakerOn, turns])

  const attachDisplayStream = useCallback(
    (stream: MediaStream) => {
      displayStreamRef.current?.getTracks().forEach((track) => track.stop())
      displayStreamRef.current = stream
      if (videoRef.current) videoRef.current.srcObject = stream
      setScreenOff(false)
      const displayTrack = stream.getVideoTracks()[0]
      displayTrack?.addEventListener('ended', () => {
        if (displayStreamRef.current !== stream) return
        displayStreamRef.current = null
        setScreenOff(true)
        setStatus('error')
        setDeviceError(t('settings.cyberColleague.screenShareStopped'))
      })
    },
    [t]
  )

  useEffect(() => {
    let cancelled = false

    const connect = async () => {
      if (!navigator.mediaDevices?.getUserMedia || !navigator.mediaDevices?.getDisplayMedia) {
        setStatus('error')
        setDeviceError(t('settings.cyberColleague.mediaUnavailable'))
        return
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false })
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop())
          return
        }
        streamRef.current = stream
        setMicrophoneConnected(true)
        startMicrophoneMeter(stream, audioContextRef, audioFrameRef, setMicLevel)

        const displayStream = await navigator.mediaDevices.getDisplayMedia({
          audio: false,
          video: { frameRate: 8 }
        })
        if (cancelled) {
          displayStream.getTracks().forEach((track) => track.stop())
          stream.getTracks().forEach((track) => track.stop())
          return
        }
        attachDisplayStream(displayStream)
        setStatus('active')
        setDeviceError('')
      } catch (caught) {
        const name = caught instanceof DOMException ? caught.name : ''
        setScreenOff(true)
        setStatus('error')
        setDeviceError(
          name === 'NotAllowedError'
            ? t('settings.cyberColleague.mediaPermissionDenied')
            : t('settings.cyberColleague.mediaConnectionFailed')
        )
      }
    }

    void connect()
    return () => {
      cancelled = true
      recognitionRef.current?.stop()
      if (voiceSendTimerRef.current !== null) window.clearTimeout(voiceSendTimerRef.current)
      voiceSendTimerRef.current = null
      window.speechSynthesis?.cancel()
      if (audioFrameRef.current !== null) window.cancelAnimationFrame(audioFrameRef.current)
      audioFrameRef.current = null
      void audioContextRef.current?.close()
      audioContextRef.current = null
      const displayStream = displayStreamRef.current
      displayStreamRef.current = null
      displayStream?.getTracks().forEach((track) => track.stop())
      streamRef.current?.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
  }, [attachDisplayStream, t])

  useEffect(() => {
    if (status !== 'active') return
    const timer = window.setInterval(() => setElapsedSeconds((value) => value + 1), 1000)
    return () => window.clearInterval(timer)
  }, [status])

  const toggleMuted = () => {
    const next = !muted
    streamRef.current?.getAudioTracks().forEach((track) => {
      track.enabled = !next
    })
    setMuted(next)
    if (next) setMicLevel(0)
  }

  const restartScreenShare = async () => {
    if (!navigator.mediaDevices?.getDisplayMedia) return
    setStatus('connecting')
    setDeviceError('')
    try {
      const displayStream = await navigator.mediaDevices.getDisplayMedia({
        audio: false,
        video: { frameRate: 8 }
      })
      attachDisplayStream(displayStream)
      setStatus('active')
    } catch (caught) {
      const name = caught instanceof DOMException ? caught.name : ''
      setScreenOff(true)
      setStatus('error')
      setDeviceError(
        name === 'NotAllowedError'
          ? t('settings.cyberColleague.screenPermissionDenied')
          : t('settings.cyberColleague.screenConnectionFailed')
      )
    }
  }

  const toggleScreenSharing = () => {
    if (screenOff || !displayStreamRef.current) {
      void restartScreenShare()
      return
    }
    const displayStream = displayStreamRef.current
    displayStreamRef.current = null
    displayStream.getTracks().forEach((track) => track.stop())
    setScreenOff(true)
    setStatus('error')
    setDeviceError(t('settings.cyberColleague.screenShareStopped'))
  }

  const stopDictation = useCallback(() => {
    if (voiceSendTimerRef.current !== null) window.clearTimeout(voiceSendTimerRef.current)
    voiceSendTimerRef.current = null
    recognitionRef.current?.stop()
    recognitionRef.current = null
    setListening(false)
  }, [])

  const toggleDictation = () => {
    if (listening) {
      stopDictation()
      return
    }

    const recognitionWindow = window as unknown as {
      SpeechRecognition?: SpeechRecognitionConstructor
      webkitSpeechRecognition?: SpeechRecognitionConstructor
    }
    const Recognition = recognitionWindow.SpeechRecognition || recognitionWindow.webkitSpeechRecognition
    if (!Recognition) {
      setDeviceError(t('settings.cyberColleague.dictationUnavailable'))
      return
    }

    if (muted) {
      streamRef.current?.getAudioTracks().forEach((track) => {
        track.enabled = true
      })
      setMuted(false)
    }

    const recognition = new Recognition()
    recognition.continuous = true
    recognition.interimResults = false
    recognition.lang = i18n?.language?.startsWith('zh') ? 'zh-CN' : 'en-US'
    recognition.onresult = (event) => {
      let transcript = ''
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        if (event.results[index].isFinal) transcript += event.results[index][0].transcript
      }
      const normalized = transcript.trim()
      const currentInput = inputRef.current.trim()
      if (normalized) {
        const combined = `${currentInput}${currentInput ? ' ' : ''}${normalized}`
        inputRef.current = combined
        onInputChange(combined)
        if (voiceSendTimerRef.current !== null) window.clearTimeout(voiceSendTimerRef.current)
        voiceSendTimerRef.current = window.setTimeout(() => {
          const message = inputRef.current.trim()
          if (!message) return
          inputRef.current = ''
          onInputChange('')
          void sendWithCurrentScreen(message)
        }, 1200)
      }
    }
    recognition.onend = () => {
      recognitionRef.current = null
      setListening(false)
    }
    recognition.onerror = () => {
      recognitionRef.current = null
      setListening(false)
      setDeviceError(t('settings.cyberColleague.dictationFailed'))
    }
    recognitionRef.current = recognition
    recognition.start()
    setDeviceError('')
    setListening(true)
  }

  const testDesktopCapture = useCallback(async () => {
    setDesktopStatus('checking')
    setDesktopSize('')
    try {
      const response = (await window.api.cyberColleague.request(
        'desktop_capture_test',
        undefined,
        CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
      )) as DesktopCaptureResponse
      if (!response?.captured) throw new Error('Desktop capture did not return an image')
      const width = Number(response.capture?.width || 0)
      const height = Number(response.capture?.height || 0)
      setDesktopSize(width > 0 && height > 0 ? `${width} × ${height}` : '')
      setDesktopStatus('success')
    } catch {
      setDesktopStatus('error')
    }
  }, [])

  useEffect(() => {
    if (status === 'active' && desktopStatus === 'idle') void testDesktopCapture()
  }, [desktopStatus, status, testDesktopCapture])

  async function sendWithCurrentScreen(message?: string) {
    await testDesktopCapture()
    onSend(message)
  }

  const closeMeeting = () => {
    stopDictation()
    onClose()
  }

  return createPortal(
    <section
      className="fixed right-4 bottom-4 z-50 flex max-h-[calc(100vh-2rem)] w-[min(24rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-2xl motion-safe:transition-[max-height] motion-safe:duration-200"
      aria-label={t('settings.cyberColleague.videoMeetingTitle')}>
      <div
        className={`flex items-center justify-between gap-3 px-3 py-2.5 ${minimized ? '' : 'border-border-muted border-b'}`}>
        <div className="flex items-center gap-2.5">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-background-subtle text-foreground">
            <ScreenShare className="size-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <div className="font-medium text-foreground text-sm">{t('settings.cyberColleague.videoMeetingTitle')}</div>
            <div className="mt-0.5 truncate text-foreground-muted text-xs">
              {status === 'active'
                ? t('settings.cyberColleague.meetingDuration', { duration: formatDuration(elapsedSeconds) })
                : status === 'connecting'
                  ? t('settings.cyberColleague.meetingConnecting')
                  : t('settings.cyberColleague.meetingDeviceProblem')}
            </div>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {!minimized && (
            <Badge variant="outline" className="gap-1.5">
              <span className={`size-1.5 rounded-full ${status === 'active' ? 'bg-success' : 'bg-warning'}`} />
              {status === 'active'
                ? t('settings.cyberColleague.meetingLive')
                : t('settings.cyberColleague.meetingPreparing')}
            </Badge>
          )}
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => setMinimized((value) => !value)}
            aria-label={t(
              minimized ? 'settings.cyberColleague.restoreMeeting' : 'settings.cyberColleague.minimizeMeeting'
            )}>
            {minimized ? <Maximize2 /> : <Minus />}
          </Button>
          {minimized && (
            <Button
              variant="ghost"
              size="icon-sm"
              onClick={closeMeeting}
              aria-label={t('settings.cyberColleague.endMeeting')}>
              <PhoneOff />
            </Button>
          )}
        </div>
      </div>

      {!minimized && (
        <>
          <div className="min-h-0 flex-1 overflow-y-auto">
            <div className="p-3">
              <div className="relative aspect-video overflow-hidden rounded-xl bg-muted">
                <video
                  ref={videoRef}
                  autoPlay
                  muted
                  playsInline
                  className={`h-full w-full object-contain ${screenOff || status !== 'active' ? 'invisible' : ''}`}
                  aria-label={t('settings.cyberColleague.sharedDesktop')}
                />
                {(screenOff || status !== 'active') && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-foreground-muted">
                    {status === 'connecting' ? (
                      <Radio className="size-6 animate-pulse" />
                    ) : (
                      <ScreenShareOff className="size-6" />
                    )}
                    <span className="text-xs">
                      {status === 'connecting'
                        ? t('settings.cyberColleague.screenConnecting')
                        : t('settings.cyberColleague.screenShareStopped')}
                    </span>
                    {screenOff && (
                      <Button variant="outline" size="sm" onClick={() => void restartScreenShare()}>
                        <ScreenShare />
                        {t('settings.cyberColleague.shareAgain')}
                      </Button>
                    )}
                  </div>
                )}
                <span className="absolute bottom-2 left-2 rounded-md bg-popover px-2 py-1 text-foreground text-xs shadow-md">
                  {t('settings.cyberColleague.sharedDesktop')}
                </span>
                <span className="absolute top-2 right-2 flex items-center gap-1.5 rounded-lg bg-popover px-2 py-1.5 text-[11px] text-foreground shadow-md">
                  <img src={AppLogo} alt="" className="size-5 rounded" draggable={false} />
                  {streamingReply
                    ? t('settings.cyberColleague.colleagueSpeaking')
                    : t('settings.cyberColleague.colleagueWatching')}
                </span>
              </div>
            </div>

            <div className="space-y-2 border-border-muted border-t px-3 py-3">
              <div className="flex items-center gap-3" role="status" aria-live="polite">
                <span
                  className={`flex size-8 shrink-0 items-center justify-center rounded-lg ${muted ? 'bg-background-subtle text-foreground-muted' : 'bg-success-bg text-success'}`}>
                  {muted ? <MicOff className="size-4" /> : <Mic className="size-4" />}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-foreground text-xs">{t('settings.cyberColleague.microphone')}</div>
                  <div className="mt-0.5 truncate text-[11px] text-foreground-muted">
                    {muted
                      ? t('settings.cyberColleague.microphoneMuted')
                      : !microphoneConnected
                        ? t('settings.cyberColleague.microphoneWaiting')
                        : micLevel >= 0.06
                          ? t('settings.cyberColleague.microphoneReceiving')
                          : t('settings.cyberColleague.microphoneConnected')}
                  </div>
                </div>
                <div className="flex h-5 items-end gap-0.5" aria-hidden="true">
                  {[0.12, 0.28, 0.45, 0.65, 0.85].map((threshold) => (
                    <span
                      key={threshold}
                      className={`w-1 rounded-sm ${!muted && micLevel >= threshold ? 'bg-success' : 'bg-border'}`}
                      style={{ height: `${Math.round(5 + threshold * 14)}px` }}
                    />
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-3" role="status" aria-live="polite">
                <span
                  className={`flex size-8 shrink-0 items-center justify-center rounded-lg ${desktopStatus === 'success' ? 'bg-success-bg text-success' : 'bg-background-subtle text-foreground-muted'}`}>
                  {desktopStatus === 'success' ? (
                    <CheckCircle2 className="size-4" />
                  ) : (
                    <MonitorUp className={`size-4 ${desktopStatus === 'checking' ? 'animate-pulse' : ''}`} />
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="font-medium text-foreground text-xs">
                    {t('settings.cyberColleague.desktopAccess')}
                  </div>
                  <div className="mt-0.5 truncate text-[11px] text-foreground-muted">
                    {desktopStatus === 'checking'
                      ? t('settings.cyberColleague.desktopTesting')
                      : desktopStatus === 'success'
                        ? t('settings.cyberColleague.desktopReady', { size: desktopSize })
                        : desktopStatus === 'error'
                          ? t('settings.cyberColleague.desktopFailed')
                          : t('settings.cyberColleague.desktopNotTested')}
                  </div>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void testDesktopCapture()}
                  loading={desktopStatus === 'checking'}>
                  {t('settings.cyberColleague.refreshDesktopCapture')}
                </Button>
              </div>
            </div>

            <div className="space-y-2 border-border-muted border-t p-3">
              <ConversationThread turns={turns} streamingReply={streamingReply} className="max-h-40 min-h-28" />
              <ConversationComposer
                value={input}
                onValueChange={onInputChange}
                onSend={() => void sendWithCurrentScreen()}
                sending={sending}
                compact
                leadingAction={
                  <Button
                    variant={listening ? 'secondary' : 'ghost'}
                    size="sm"
                    onClick={toggleDictation}
                    aria-pressed={listening}>
                    {listening ? <MicOff /> : <Mic />}
                    {t(listening ? 'settings.cyberColleague.stopDictation' : 'settings.cyberColleague.startDictation')}
                  </Button>
                }
              />
              {listening && (
                <p className="text-[11px] text-success" role="status">
                  {t('settings.cyberColleague.dictationListening')}
                </p>
              )}
            </div>

            {deviceError && (
              <div className="mx-3 mb-3 rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-warning-text text-xs leading-5">
                {deviceError}
              </div>
            )}
          </div>

          <div className="grid grid-cols-4 gap-1 border-border-muted border-t px-2 py-2">
            <Button
              variant={muted ? 'secondary' : 'outline'}
              size="sm"
              className="h-auto flex-col gap-1 py-2 text-[11px]"
              onClick={toggleMuted}
              disabled={!microphoneConnected}
              aria-pressed={muted}>
              {muted ? <MicOff /> : <Mic />}
              <span className="whitespace-nowrap">
                {t(muted ? 'settings.cyberColleague.unmute' : 'settings.cyberColleague.mute')}
              </span>
            </Button>
            <Button
              variant={screenOff ? 'secondary' : 'outline'}
              size="sm"
              className="h-auto flex-col gap-1 py-2 text-[11px]"
              onClick={toggleScreenSharing}
              aria-pressed={!screenOff}>
              {screenOff ? <ScreenShareOff /> : <ScreenShare />}
              <span className="whitespace-nowrap">{t('settings.cyberColleague.screenControl')}</span>
            </Button>
            <Button
              variant={speakerOn ? 'outline' : 'secondary'}
              size="sm"
              className="h-auto flex-col gap-1 py-2 text-[11px]"
              onClick={() => {
                if (speakerOn) window.speechSynthesis?.cancel()
                setSpeakerOn((value) => !value)
              }}
              aria-pressed={speakerOn}>
              {speakerOn ? <Volume2 /> : <VolumeX />}
              <span className="whitespace-nowrap">{t('settings.cyberColleague.speakerControl')}</span>
            </Button>
            <Button
              variant="destructive"
              size="sm"
              className="h-auto flex-col gap-1 py-2 text-[11px]"
              onClick={closeMeeting}>
              <PhoneOff />
              <span className="whitespace-nowrap">{t('settings.cyberColleague.endMeetingShort')}</span>
            </Button>
          </div>
        </>
      )}
    </section>,
    document.body
  )
}

function startMicrophoneMeter(
  stream: MediaStream,
  audioContextRef: { current: AudioContext | null },
  audioFrameRef: { current: number | null },
  setMicLevel: (level: number) => void
) {
  const AudioContextConstructor = window.AudioContext
  if (!AudioContextConstructor || stream.getAudioTracks().length === 0) return

  const audioContext = new AudioContextConstructor()
  const analyser = audioContext.createAnalyser()
  analyser.fftSize = 512
  analyser.smoothingTimeConstant = 0.72
  audioContext.createMediaStreamSource(stream).connect(analyser)
  audioContextRef.current = audioContext

  const samples = new Uint8Array(analyser.fftSize)
  const update = () => {
    analyser.getByteTimeDomainData(samples)
    let squareSum = 0
    for (const value of samples) {
      const centered = (value - 128) / 128
      squareSum += centered * centered
    }
    const rms = Math.sqrt(squareSum / samples.length)
    setMicLevel(Math.min(1, rms * 7.5))
    audioFrameRef.current = window.requestAnimationFrame(update)
  }
  update()
}

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}
