class DoubaoPcmProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.buffer = new ArrayBuffer(640)
    this.pcm = new DataView(this.buffer)
    this.index = 0
    this.squared = 0
  }

  process(inputs) {
    for (const sample of inputs[0]?.[0] ?? []) {
      const normalized = Math.max(-1, Math.min(1, sample))
      this.pcm.setInt16(this.index * 2, normalized * (normalized < 0 ? 32768 : 32767), true)
      this.squared += normalized * normalized
      if (++this.index === 320) {
        this.port.postMessage({ frame: new Uint8Array(this.buffer), rms: Math.sqrt(this.squared / 320) }, [this.buffer])
        this.buffer = new ArrayBuffer(640)
        this.pcm = new DataView(this.buffer)
        this.index = 0
        this.squared = 0
      }
    }
    return true
  }
}

registerProcessor('cybercolleague-doubao-pcm', DoubaoPcmProcessor)
