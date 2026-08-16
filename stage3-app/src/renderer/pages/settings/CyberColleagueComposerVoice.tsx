import { Button } from '@cherrystudio/ui'
import { CYBERCOLLEAGUE_DESKTOP_SESSION_KEY } from '@shared/cybercolleague'
import { LoaderCircle, Mic, MicOff } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { createVoiceActivityDetector, type VoiceActivityDetector } from './VoiceActivityCapture'

type ComposerVoiceState = 'idle' | 'starting' | 'listening' | 'transcribing'

type ComposerVoiceProps = {
  disabled?: boolean
  onError: (message: string) => void
  onTranscript: (transcript: string) => Promise<void> | void
}

type ConversationVoiceResponse = {
  segments?: unknown
  transcript?: string
}

/** A pause-delimited voice input for supplementing the current task. */
export function CyberColleagueComposerVoice({ disabled, onError, onTranscript }: ComposerVoiceProps) {
  const { t } = useTranslation()
  const detectorRef = useRef<VoiceActivityDetector | null>(null)
  const microphoneRef = useRef<MediaStream | null>(null)
  const submittingRef = useRef(false)
  const mountedRef = useRef(true)
  const [state, setState] = useState<ComposerVoiceState>('idle')

  const stopListening = useCallback(async () => {
    const detector = detectorRef.current
    detectorRef.current = null
    if (detector) await detector.stop()
    const stream = microphoneRef.current
    microphoneRef.current = null
    stream?.getTracks().forEach((track) => track.stop())
  }, [])

  const submitSpeech = useCallback(
    async (audio: Blob) => {
      if (submittingRef.current || audio.size === 0) return
      submittingRef.current = true
      if (mountedRef.current) setState('transcribing')
      try {
        await stopListening()
        const response = (await window.api.cyberColleague.request(
          'conversation_voice_chunk',
          { data_url: await blobToDataUrl(audio), mime_type: audio.type || 'audio/wav' },
          CYBERCOLLEAGUE_DESKTOP_SESSION_KEY
        )) as ConversationVoiceResponse
        const transcript = transcriptFrom(response)
        if (!transcript) throw new Error(t('settings.cyberColleague.voiceSupplementNotRecognized'))
        await onTranscript(transcript)
      } catch (error) {
        onError(normalizeError(error, t('settings.cyberColleague.voiceSupplementFailed')))
      } finally {
        submittingRef.current = false
        if (mountedRef.current) setState('idle')
      }
    },
    [onError, onTranscript, stopListening, t]
  )

  const startListening = useCallback(async () => {
    if (disabled || state !== 'idle') return
    setState('starting')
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
        onActivity: () => undefined,
        onSpeechStart: () => mountedRef.current && setState('listening'),
        onSpeechEnd: (audio) => void submitSpeech(audio)
      })
      if (mountedRef.current) setState('listening')
    } catch (error) {
      await stopListening()
      if (mountedRef.current) setState('idle')
      onError(normalizeError(error, t('settings.cyberColleague.voiceSupplementFailed')))
    }
  }, [disabled, onError, state, stopListening, submitSpeech, t])

  const cancelListening = useCallback(async () => {
    await stopListening()
    if (mountedRef.current) setState('idle')
  }, [stopListening])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      void stopListening()
    }
  }, [stopListening])

  const active = state === 'starting' || state === 'listening'
  const label = t(
    state === 'starting'
      ? 'settings.cyberColleague.voiceSupplementStarting'
      : state === 'listening'
        ? 'settings.cyberColleague.voiceSupplementListening'
        : state === 'transcribing'
          ? 'settings.cyberColleague.voiceSupplementTranscribing'
          : 'settings.cyberColleague.voiceSupplement'
  )

  return (
    <Button
      variant={active ? 'secondary' : 'ghost'}
      size="icon-sm"
      disabled={disabled || state === 'transcribing'}
      aria-label={label}
      aria-pressed={active}
      title={label}
      onClick={active ? () => void cancelListening() : () => void startListening()}>
      {state === 'starting' || state === 'transcribing' ? (
        <LoaderCircle className="animate-spin" />
      ) : state === 'listening' ? (
        <MicOff />
      ) : (
        <Mic />
      )}
    </Button>
  )
}

function transcriptFrom(response: ConversationVoiceResponse): string {
  if (typeof response.transcript === 'string' && response.transcript.trim()) return response.transcript.trim()
  if (!Array.isArray(response.segments)) return ''
  return response.segments
    .filter((segment): segment is string => typeof segment === 'string' && Boolean(segment.trim()))
    .join(' ')
    .trim()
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

function normalizeError(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message.trim()) return error.message.trim()
  if (typeof error === 'string' && error.trim()) return error.trim()
  return fallback
}
