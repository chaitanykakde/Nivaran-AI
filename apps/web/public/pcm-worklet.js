/* Downsample microphone audio to 16 kHz PCM16 for live Deepgram STT.
   Audio stays in memory and is never stored by the page. */
class PcmWorklet extends AudioWorkletProcessor {
  constructor() {
    super()
    this._ratio = sampleRate / 16000
    this._pending = []
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0]
    if (!channel || channel.length === 0) return true

    let sum = 0
    for (let i = 0; i < channel.length; i++) sum += channel[i] * channel[i]
    const rms = Math.sqrt(sum / channel.length)

    const needed = Math.floor(channel.length / this._ratio)
    const pcm = new Int16Array(needed)
    for (let i = 0; i < needed; i++) {
      const src = Math.min(channel.length - 1, Math.floor(i * this._ratio))
      const s = Math.max(-1, Math.min(1, channel[src]))
      pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff
    }
    this.port.postMessage({ pcm: pcm.buffer, rms }, [pcm.buffer])
    return true
  }
}

registerProcessor('pcm-worklet', PcmWorklet)
