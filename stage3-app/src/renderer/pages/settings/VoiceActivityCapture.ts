import { MicVAD, utils } from '@ricky0123/vad-web'

export type VoiceActivityDetector = {
  stop: () => Promise<void>
}

type VoiceActivityDetectorOptions = {
  onActivity: (probability: number) => void
  onSpeechEnd: (audio: Blob) => void
  onSpeechStart: () => void
  stream: MediaStream
}

/**
 * Use Silero VAD to turn a continuous microphone stream into complete,
 * pause-delimited 16 kHz WAV utterances. The model runs locally in the
 * renderer; only detected speech is sent to the transcription bridge.
 */
export async function createVoiceActivityDetector({
  onActivity,
  onSpeechEnd,
  onSpeechStart,
  stream
}: VoiceActivityDetectorOptions): Promise<VoiceActivityDetector> {
  const assetBasePath = new URL('../../vad/', document.baseURI).href
  const vad = await MicVAD.new({
    baseAssetPath: assetBasePath,
    getStream: async () => stream,
    minSpeechMs: 320,
    model: 'v5',
    negativeSpeechThreshold: 0.25,
    onFrameProcessed: (probabilities) => onActivity(clampProbability(probabilities.isSpeech)),
    onSpeechEnd: (audio) => {
      const wav = utils.encodeWAV(audio, 1, 16_000, 1, 16)
      onSpeechEnd(new Blob([wav], { type: 'audio/wav' }))
    },
    onSpeechRealStart: onSpeechStart,
    onSpeechStart: () => undefined,
    onVADMisfire: () => onActivity(0),
    onnxWASMBasePath: assetBasePath,
    pauseStream: async () => undefined,
    positiveSpeechThreshold: 0.5,
    preSpeechPadMs: 480,
    processorType: 'AudioWorklet',
    redemptionMs: 700,
    resumeStream: async () => stream,
    startOnLoad: false,
    submitUserSpeechOnPause: true
  })
  await vad.start()

  let stopped = false
  return {
    stop: async () => {
      if (stopped) return
      stopped = true
      await vad.destroy()
    }
  }
}

function clampProbability(value: number): number {
  if (!Number.isFinite(value)) return 0
  return Math.min(1, Math.max(0, value))
}
