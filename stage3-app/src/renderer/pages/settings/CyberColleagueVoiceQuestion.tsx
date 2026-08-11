import { Button } from '@cherrystudio/ui'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { LoaderCircle, Mic, RotateCcw, Volume2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { createVoiceActivityDetector, type VoiceActivityDetector } from './VoiceActivityCapture'

type VoiceQuestionState = 'speaking' | 'starting' | 'listening' | 'transcribing' | 'error'

type VoiceQuestionProps = {
  question: string
  requestMethod?: 'intake_answer_chunk' | 'execution_answer_chunk'
  onAnswered: (transcript: string) => Promise<void> | void
  onError: (message: string) => void
}

type AnswerChunkResponse = {
  segments?: unknown
  transcript?: string
}

export function CyberColleagueVoiceQuestion({
  question,
  requestMethod = 'intake_answer_chunk',
  onAnswered,
  onError
}: VoiceQuestionProps) {
  const { t } = useTranslation()
  const detectorRef = useRef<VoiceActivityDetector | null>(null)
  const microphoneRef = useRef<MediaStream | null>(null)
  const submittingRef = useRef(false)
  const mountedRef = useRef(true)
  const [state, setState] = useState<VoiceQuestionState>('speaking')
  const [audioLevel, setAudioLevel] = useState(0)

  const stopListening = useCallback(async () => {
    const detector = detectorRef.current
    detectorRef.current = null
    if (detector) await detector.stop()
    const stream = microphoneRef.current
    microphoneRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
    setAudioLevel(0)
  }, [])

  const submitAnswer = useCallback(
    async (audio: Blob) => {
      if (submittingRef.current || audio.size === 0) return
      submittingRef.current = true
      if (mountedRef.current) setState('transcribing')
      try {
        await stopListening()
        const dataUrl = await blobToDataUrl(audio)
        const response = (await window.api.cyberColleague.request(
          requestMethod,
          { data_url: dataUrl, mime_type: audio.type || 'audio/wav' },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )) as AnswerChunkResponse
        const transcript = transcriptFrom(response)
        if (!transcript) throw new Error(t('settings.cyberColleague.voiceAnswerNotRecognized'))
        await onAnswered(transcript)
      } catch (error) {
        if (mountedRef.current) setState('error')
        onError(normalizeVoiceError(error, t('settings.cyberColleague.voiceAnswerFailed')))
      } finally {
        submittingRef.current = false
      }
    },
    [onAnswered, onError, requestMethod, stopListening, t]
  )

  const startListening = useCallback(async () => {
    if (submittingRef.current) return
    window.speechSynthesis?.cancel()
    await stopListening()
    if (mountedRef.current) setState('starting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          autoGainControl: true,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        },
        video: false
      })
      microphoneRef.current = stream
      detectorRef.current = await createVoiceActivityDetector({
        stream,
        onActivity: (level) => mountedRef.current && setAudioLevel(level),
        onSpeechStart: () => mountedRef.current && setState('listening'),
        onSpeechEnd: (audio) => void submitAnswer(audio)
      })
      if (mountedRef.current) setState('listening')
    } catch (error) {
      await stopListening()
      if (mountedRef.current) setState('error')
      onError(normalizeVoiceError(error, t('settings.cyberColleague.voiceAnswerFailed')))
    }
  }, [onError, stopListening, submitAnswer, t])

  const speakQuestion = useCallback(() => {
    const synthesis = window.speechSynthesis
    if (!synthesis || typeof SpeechSynthesisUtterance === 'undefined') {
      void startListening()
      return
    }
    void stopListening()
    synthesis.cancel()
    setState('speaking')
    const utterance = new SpeechSynthesisUtterance(question)
    utterance.lang = 'zh-CN'
    utterance.rate = 0.96
    utterance.pitch = 1
    utterance.voice = preferredChineseVoice(synthesis.getVoices())
    utterance.onend = () => void startListening()
    utterance.onerror = () => void startListening()
    synthesis.speak(utterance)
  }, [question, startListening, stopListening])

  useEffect(() => {
    mountedRef.current = true
    speakQuestion()
    return () => {
      mountedRef.current = false
      window.speechSynthesis?.cancel()
      void stopListening()
    }
  }, [speakQuestion, stopListening])

  const activeBars = Math.min(5, Math.max(state === 'listening' ? 1 : 0, Math.ceil(audioLevel * 5)))
  const stateLabel = t(`settings.cyberColleague.voiceQuestionStates.${state}`)

  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-background-subtle px-3 py-2.5">
      <div className="flex min-w-0 items-center gap-2.5" role="status" aria-live="polite">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-success-bg text-success">
          {state === 'speaking' ? (
            <Volume2 className="size-4" aria-hidden="true" />
          ) : state === 'starting' || state === 'transcribing' ? (
            <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
          ) : (
            <Mic className="size-4" aria-hidden="true" />
          )}
        </span>
        <div className="min-w-0">
          <p className="truncate font-medium text-foreground text-sm">{stateLabel}</p>
          <p className="mt-0.5 truncate text-foreground-muted text-xs">
            {state === 'listening'
              ? t('settings.cyberColleague.voiceAnswerPauseHint')
              : t('settings.cyberColleague.voiceQuestionHint')}
          </p>
        </div>
        {state === 'listening' && (
          <div className="ml-1 flex h-5 items-center gap-1" aria-label={t('settings.cyberColleague.microphoneLevel')}>
            {[6, 10, 16, 10, 6].map((height, index) => (
              <span
                key={`${height}-${index}`}
                className={`w-1 rounded-full ${index < activeBars ? 'bg-success' : 'bg-border'}`}
                style={{ height }}
              />
            ))}
          </div>
        )}
      </div>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={state === 'error' ? () => void startListening() : speakQuestion}
        disabled={state === 'starting' || state === 'transcribing'}
        aria-label={
          state === 'error'
            ? t('settings.cyberColleague.voiceAnswerRetry')
            : t('settings.cyberColleague.voiceQuestionReplay')
        }>
        <RotateCcw />
      </Button>
    </div>
  )
}

function transcriptFrom(response: AnswerChunkResponse): string {
  if (typeof response.transcript === 'string' && response.transcript.trim()) return response.transcript.trim()
  if (!Array.isArray(response.segments)) return ''
  return response.segments
    .filter((segment): segment is string => typeof segment === 'string' && Boolean(segment.trim()))
    .join(' ')
    .trim()
}

function preferredChineseVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  return (
    voices.find((voice) => /^zh-(?:CN|Hans)/i.test(voice.lang)) ||
    voices.find((voice) => /^zh/i.test(voice.lang)) ||
    null
  )
}

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () =>
      typeof reader.result === 'string' ? resolve(reader.result) : reject(new Error('Microphone encoding failed'))
    reader.onerror = () => reject(reader.error || new Error('Microphone encoding failed'))
    reader.readAsDataURL(blob)
  })
}

function normalizeVoiceError(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : String(error || '')
  return message.replace(/^Error invoking remote method '[^']+':\s*(?:Error:\s*)?/, '').trim() || fallback
}
