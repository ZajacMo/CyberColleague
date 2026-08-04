import { Badge, Button } from '@cherrystudio/ui'
import { AppLogo } from '@renderer/config/env'
import { Camera, CameraOff, Mic, MicOff, PhoneOff, Radio, Video, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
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

type CyberColleagueMeetingRoomProps = {
  turns: ConversationTurn[]
  streamingReply: string
  input: string
  onInputChange: (value: string) => void
  onSend: () => void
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
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const inputRef = useRef(input)
  const spokenTurnCountRef = useRef(turns.length)
  const [status, setStatus] = useState<'active' | 'connecting' | 'error'>('connecting')
  const [deviceError, setDeviceError] = useState('')
  const [muted, setMuted] = useState(false)
  const [cameraOff, setCameraOff] = useState(false)
  const [speakerOn, setSpeakerOn] = useState(true)
  const [listening, setListening] = useState(false)
  const [elapsedSeconds, setElapsedSeconds] = useState(0)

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

  useEffect(() => {
    let cancelled = false

    const connect = async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        setStatus('error')
        setDeviceError(t('settings.cyberColleague.mediaUnavailable'))
        return
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: true })
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop())
          return
        }
        streamRef.current = stream
        if (videoRef.current) videoRef.current.srcObject = stream
        setStatus('active')
      } catch (caught) {
        const name = caught instanceof DOMException ? caught.name : ''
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
      window.speechSynthesis?.cancel()
      streamRef.current?.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }
  }, [t])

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
  }

  const toggleCamera = () => {
    const next = !cameraOff
    streamRef.current?.getVideoTracks().forEach((track) => {
      track.enabled = !next
    })
    setCameraOff(next)
  }

  const stopDictation = useCallback(() => {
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
      if (normalized) onInputChange(`${currentInput}${currentInput ? ' ' : ''}${normalized}`)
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

  const closeMeeting = () => {
    stopDictation()
    onClose()
  }

  return (
    <section
      className="overflow-hidden rounded-2xl border border-border bg-card"
      aria-label={t('settings.cyberColleague.videoMeetingTitle')}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-border-muted border-b px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className="flex size-8 items-center justify-center rounded-lg bg-background-subtle text-foreground">
            <Video className="size-4" aria-hidden="true" />
          </span>
          <div>
            <div className="font-medium text-foreground text-sm">{t('settings.cyberColleague.videoMeetingTitle')}</div>
            <div className="mt-0.5 text-foreground-muted text-xs">
              {status === 'active'
                ? t('settings.cyberColleague.meetingDuration', { duration: formatDuration(elapsedSeconds) })
                : status === 'connecting'
                  ? t('settings.cyberColleague.meetingConnecting')
                  : t('settings.cyberColleague.meetingDeviceProblem')}
            </div>
          </div>
        </div>
        <Badge variant="outline" className="gap-1.5">
          <span className={`size-1.5 rounded-full ${status === 'active' ? 'bg-success' : 'bg-warning'}`} />
          {status === 'active'
            ? t('settings.cyberColleague.meetingLive')
            : t('settings.cyberColleague.meetingPreparing')}
        </Badge>
      </div>

      <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(19rem,0.75fr)]">
        <div className="grid min-h-80 gap-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
          <div className="relative min-h-56 overflow-hidden rounded-xl bg-muted">
            <video
              ref={videoRef}
              autoPlay
              muted
              playsInline
              className={`h-full w-full object-cover ${cameraOff || status !== 'active' ? 'invisible' : ''}`}
              aria-label={t('settings.cyberColleague.yourCamera')}
            />
            {(cameraOff || status !== 'active') && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-foreground-muted">
                {status === 'connecting' ? (
                  <Radio className="size-6 animate-pulse" />
                ) : (
                  <CameraOff className="size-6" />
                )}
                <span className="text-xs">
                  {status === 'connecting'
                    ? t('settings.cyberColleague.meetingConnecting')
                    : t('settings.cyberColleague.cameraOff')}
                </span>
              </div>
            )}
            <span className="absolute bottom-2 left-2 rounded-md bg-popover px-2 py-1 text-foreground text-xs shadow-md">
              {t('settings.cyberColleague.you')}
            </span>
          </div>

          <div className="relative flex min-h-56 flex-col items-center justify-center overflow-hidden rounded-xl bg-background-subtle">
            <span
              className={`flex size-20 items-center justify-center rounded-2xl bg-card transition-transform duration-200 ${streamingReply ? 'scale-105' : ''}`}>
              <img src={AppLogo} alt="" className="size-14 rounded-xl" draggable={false} />
            </span>
            <div className="mt-3 font-medium text-foreground text-sm">{t('settings.cyberColleague.colleagueName')}</div>
            <div className="mt-1 flex items-center gap-1 text-foreground-muted text-xs">
              {streamingReply ? (
                <>
                  <span className="size-1.5 animate-pulse rounded-full bg-success" />
                  {t('settings.cyberColleague.colleagueSpeaking')}
                </>
              ) : (
                t('settings.cyberColleague.colleagueListening')
              )}
            </div>
          </div>
        </div>

        <div className="flex min-h-0 flex-col gap-3">
          <div>
            <div className="font-medium text-foreground text-sm">
              {t('settings.cyberColleague.meetingConversation')}
            </div>
            <p className="mt-1 text-foreground-muted text-xs leading-5">
              {t('settings.cyberColleague.meetingConversationDescription')}
            </p>
          </div>
          <ConversationThread turns={turns} streamingReply={streamingReply} className="min-h-44 flex-1" />
          <ConversationComposer
            value={input}
            onValueChange={onInputChange}
            onSend={onSend}
            sending={sending}
            compact
            leadingAction={
              <Button
                variant={listening ? 'secondary' : 'ghost'}
                size="icon-sm"
                onClick={toggleDictation}
                aria-pressed={listening}
                aria-label={
                  listening ? t('settings.cyberColleague.stopDictation') : t('settings.cyberColleague.startDictation')
                }>
                {listening ? <MicOff /> : <Mic />}
              </Button>
            }
          />
        </div>
      </div>

      {deviceError && (
        <div className="mx-4 mb-3 rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-warning-text text-xs leading-5">
          {deviceError}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-center gap-2 border-border-muted border-t px-4 py-3">
        <Button
          variant={muted ? 'secondary' : 'outline'}
          size="sm"
          onClick={toggleMuted}
          disabled={status !== 'active'}
          aria-pressed={muted}>
          {muted ? <MicOff /> : <Mic />}
          {t(muted ? 'settings.cyberColleague.unmute' : 'settings.cyberColleague.mute')}
        </Button>
        <Button
          variant={cameraOff ? 'secondary' : 'outline'}
          size="sm"
          onClick={toggleCamera}
          disabled={status !== 'active'}
          aria-pressed={cameraOff}>
          {cameraOff ? <CameraOff /> : <Camera />}
          {t(cameraOff ? 'settings.cyberColleague.turnCameraOn' : 'settings.cyberColleague.turnCameraOff')}
        </Button>
        <Button
          variant={speakerOn ? 'outline' : 'secondary'}
          size="sm"
          onClick={() => {
            if (speakerOn) window.speechSynthesis?.cancel()
            setSpeakerOn((value) => !value)
          }}
          aria-pressed={speakerOn}>
          {speakerOn ? <Volume2 /> : <VolumeX />}
          {t(speakerOn ? 'settings.cyberColleague.turnSpeakerOff' : 'settings.cyberColleague.turnSpeakerOn')}
        </Button>
        <Button variant="destructive" size="sm" onClick={closeMeeting}>
          <PhoneOff />
          {t('settings.cyberColleague.endMeeting')}
        </Button>
      </div>
    </section>
  )
}

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const remainder = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`
}
