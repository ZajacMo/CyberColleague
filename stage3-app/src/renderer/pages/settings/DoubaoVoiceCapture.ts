import type { DoubaoVoiceEvent } from '@shared/cybercolleague'

import workletUrl from './DoubaoPcmProcessor.js?url'
import type { VoiceActivityDetector } from './VoiceActivityCapture'

type Options = {
  stream: MediaStream
  signal: AbortSignal
  prepare: () => Promise<boolean>
  onActivity: (level: number) => void
  onSpeechStart: () => void
  onTranscript: (text: string) => void
  onError: (message: string) => void
}

export async function startDoubaoVoice({
  stream,
  signal,
  prepare,
  onActivity,
  onSpeechStart,
  onTranscript,
  onError
}: Options): Promise<VoiceActivityDetector | null | undefined> {
  const api = window.api.cyberColleague.doubaoVoice
  if (!api) return
  let context: AudioContext | undefined
  let worklet: AudioWorkletNode | undefined
  let source: MediaStreamAudioSourceNode | undefined
  let started = false
  let stopping = false
  let playAt = 0
  let lastMeterUpdate = 0
  const playing = new Set<AudioBufferSourceNode>()

  const silencePlayback = () => {
    for (const node of playing) node.stop()
    playing.clear()
    playAt = 0
  }
  const receive = (event: DoubaoVoiceEvent) => {
    if (signal.aborted) return
    switch (event.type) {
      case 'speech-start':
        silencePlayback()
        onSpeechStart()
        break
      case 'transcript':
        onTranscript(event.text)
        break
      case 'error':
        silencePlayback()
        onError(event.message)
        break
      case 'audio': {
        if (!context || stopping || playAt - context.currentTime > 12) return
        const bytes = Uint8Array.from(atob(event.data), (character) => character.charCodeAt(0))
        const samples = Math.floor(bytes.byteLength / 2)
        if (samples === 0) return
        const buffer = context.createBuffer(1, samples, 24000)
        const pcm = new DataView(bytes.buffer)
        const channel = buffer.getChannelData(0)
        for (let index = 0; index < samples; index++) channel[index] = pcm.getInt16(index * 2, true) / 32768
        const node = context.createBufferSource()
        node.buffer = buffer
        node.connect(context.destination)
        node.onended = () => {
          playing.delete(node)
          node.disconnect()
        }
        playing.add(node)
        playAt = Math.max(playAt, context.currentTime + 0.02)
        node.start(playAt)
        playAt += buffer.duration
        break
      }
    }
  }
  const unsubscribe = api.subscribe(receive)
  const stop = async () => {
    if (stopping) return
    stopping = true
    worklet?.port.close()
    source?.disconnect()
    worklet?.disconnect()
    silencePlayback()
    try {
      if (started) await api.stop()
    } finally {
      unsubscribe()
      await context?.close()
    }
  }

  try {
    started = await api.start()
    if (!started) {
      await stop()
      return
    }
    if (signal.aborted) {
      await stop()
      return null
    }
    context = new AudioContext({ sampleRate: 16000 })
    if (context.sampleRate !== 16000) throw new Error('当前音频设备无法提供豆包需要的 16 kHz 音频。')
    await context.audioWorklet.addModule(workletUrl)
    worklet = new AudioWorkletNode(context, 'cybercolleague-doubao-pcm', { numberOfOutputs: 0 })
    worklet.port.onmessage = ({ data }: MessageEvent<{ frame: Uint8Array; rms: number }>) => {
      if (!stopping && !signal.aborted) {
        api.append(data.frame)
        const now = performance.now()
        if (now - lastMeterUpdate >= 100) {
          lastMeterUpdate = now
          onActivity(Math.min(1, data.rms * 8))
        }
      }
    }
    source = context.createMediaStreamSource(stream)
    await context.resume()
    if (signal.aborted || !(await prepare()) || signal.aborted) {
      await stop()
      return null
    }
    source.connect(worklet)
    return { stop }
  } catch (error) {
    await stop()
    throw error
  }
}
