import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  destroy: vi.fn(async () => undefined),
  encodeWAV: vi.fn(
    (_audio: Float32Array, _channels: number, _sampleRate: number, _format: number, _bitDepth: number) =>
      new ArrayBuffer(48)
  ),
  start: vi.fn(async () => undefined),
  create: vi.fn()
}))

vi.mock('@ricky0123/vad-web', () => ({
  MicVAD: { new: (options: unknown) => mocks.create(options) },
  utils: {
    encodeWAV: (audio: Float32Array, channels: number, sampleRate: number, format: number, bitDepth: number) =>
      mocks.encodeWAV(audio, channels, sampleRate, format, bitDepth)
  }
}))

const { createVoiceActivityDetector } = await import('./VoiceActivityCapture')

describe('createVoiceActivityDetector', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.create.mockResolvedValue({ start: mocks.start, destroy: mocks.destroy })
  })

  it('uses local Silero assets and emits complete 16 kHz PCM WAV utterances', async () => {
    const onSpeechEnd = vi.fn()
    const stream = {} as MediaStream

    const detector = await createVoiceActivityDetector({
      stream,
      onActivity: vi.fn(),
      onSpeechStart: vi.fn(),
      onSpeechEnd
    })
    const options = mocks.create.mock.calls[0][0]
    options.onSpeechEnd(new Float32Array([0.1, -0.1]))

    expect(options.baseAssetPath).toMatch(/\/vad\/$/)
    expect(options.onnxWASMBasePath).toBe(options.baseAssetPath)
    expect(options.model).toBe('v5')
    expect(options.submitUserSpeechOnPause).toBe(true)
    await expect(options.getStream()).resolves.toBe(stream)
    expect(mocks.encodeWAV).toHaveBeenCalledWith(expect.any(Float32Array), 1, 16_000, 1, 16)
    expect(onSpeechEnd).toHaveBeenCalledWith(expect.objectContaining({ type: 'audio/wav' }))

    await detector.stop()
    await detector.stop()
    expect(mocks.destroy).toHaveBeenCalledOnce()
  })
})
