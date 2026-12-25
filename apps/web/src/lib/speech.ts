// Microphone capture for Deepgram STT.
//
// PRIVACY: live PCM (or a short fallback clip) is sent to our API, transcribed,
// and discarded. The recording is never stored by this app. The Deepgram key
// never leaves the server.

import { api } from './api'
import type { LanguageCode } from './types'

export function isSpeechSupported(): boolean {
  if (typeof window === 'undefined') return false
  return Boolean(navigator.mediaDevices?.getUserMedia) && typeof MediaRecorder !== 'undefined'
}

function pickMimeType(): string {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/mp4',
    'audio/ogg;codecs=opus',
    'audio/ogg',
  ]
  if (typeof MediaRecorder === 'undefined' || !MediaRecorder.isTypeSupported) return ''
  return candidates.find((t) => MediaRecorder.isTypeSupported(t)) || ''
}

export interface RecorderCallbacks {
  onStart?: () => void
  onError?: (code: string, message?: string) => void
}

export interface RecorderController {
  start: () => Promise<void>
  stop: () => Promise<Blob | null>
  abort: () => void
}

const MAX_MS = 60_000

export function createRecorder(cb: RecorderCallbacks = {}): RecorderController {
  let stream: MediaStream | null = null
  let recorder: MediaRecorder | null = null
  let chunks: BlobPart[] = []
  let timer: number | null = null
  let active = false

  const cleanup = () => {
    if (timer !== null) {
      window.clearTimeout(timer)
      timer = null
    }
    stream?.getTracks().forEach((t) => t.stop())
    stream = null
    recorder = null
    active = false
  }

  const start = async () => {
    if (!isSpeechSupported()) {
      cb.onError?.('not-supported', 'MediaRecorder unavailable')
      return
    }
    if (active) return
    chunks = []
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          channelCount: 1,
        },
      })
    } catch (err) {
      const name = err instanceof DOMException ? err.name : ''
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        cb.onError?.('not-allowed')
      } else {
        cb.onError?.('start-failed', err instanceof Error ? err.message : undefined)
      }
      cleanup()
      return
    }

    const mimeType = pickMimeType()
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
    } catch (err) {
      cb.onError?.('start-failed', err instanceof Error ? err.message : undefined)
      cleanup()
      return
    }

    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) chunks.push(e.data)
    }
    recorder.onerror = () => {
      cb.onError?.('record-failed')
      cleanup()
    }

    try {
      recorder.start(250)
      active = true
      cb.onStart?.()
      timer = window.setTimeout(() => {
        if (recorder && recorder.state === 'recording') recorder.stop()
      }, MAX_MS)
    } catch (err) {
      cb.onError?.('start-failed', err instanceof Error ? err.message : undefined)
      cleanup()
    }
  }

  const stop = () =>
    new Promise<Blob | null>((resolve) => {
      const rec = recorder
      if (!rec || rec.state === 'inactive') {
        cleanup()
        resolve(null)
        return
      }
      rec.onstop = () => {
        const type = rec.mimeType || pickMimeType() || 'audio/webm'
        const blob = chunks.length ? new Blob(chunks, { type }) : null
        chunks = []
        cleanup()
        resolve(blob && blob.size > 0 ? blob : null)
      }
      try {
        rec.stop()
      } catch {
        cleanup()
        resolve(null)
      }
    })

  const abort = () => {
    try {
      if (recorder && recorder.state !== 'inactive') recorder.stop()
    } catch {
      /* ignore */
    }
    chunks = []
    cleanup()
  }

  return { start, stop, abort }
}

export interface LiveSpeechHandlers {
  onStart?: () => void
  onInterim?: (text: string, language: LanguageCode) => void
  onFinal?: (text: string, language: LanguageCode) => void
  onLevel?: (level: number) => void
  onError?: (code: string, message?: string) => void
}

export interface LiveSpeechController {
  start: () => Promise<boolean>
  stop: () => void
  abort: () => void
}

function liveSocketUrl(): string {
  const base = (api.base || (typeof window !== 'undefined' ? window.location.origin : '')).replace(
    /\/+$/,
    '',
  )
  return `${base.replace(/^http/, 'ws')}/api/speech/stt/live`
}

function asLang(code: string | undefined): LanguageCode {
  return code === 'hi' || code === 'mr' || code === 'en' ? code : 'en'
}

/** Live Deepgram session: words appear while the citizen is still speaking. */
export function createLiveSpeech(cb: LiveSpeechHandlers = {}): LiveSpeechController {
  let stream: MediaStream | null = null
  let ctx: AudioContext | null = null
  let worklet: AudioWorkletNode | null = null
  let source: MediaStreamAudioSourceNode | null = null
  let socket: WebSocket | null = null
  let timer: number | null = null
  let active = false
  let finals = ''
  let language: LanguageCode = 'en'
  let settled = false

  const cleanup = () => {
    if (timer !== null) {
      window.clearTimeout(timer)
      timer = null
    }
    try {
      worklet?.disconnect()
      source?.disconnect()
    } catch {
      /* ignore */
    }
    worklet = null
    source = null
    stream?.getTracks().forEach((t) => t.stop())
    stream = null
    if (ctx) {
      void ctx.close()
      ctx = null
    }
    if (socket && socket.readyState <= WebSocket.OPEN) {
      try {
        socket.close()
      } catch {
        /* ignore */
      }
    }
    socket = null
    active = false
    cb.onLevel?.(0)
  }

  const emitFinal = () => {
    if (settled) return
    settled = true
    const text = finals.trim()
    cleanup()
    if (text) cb.onFinal?.(text, language)
    else cb.onError?.('empty')
  }

  const start = async (): Promise<boolean> => {
    if (!isSpeechSupported() || typeof AudioContext === 'undefined') return false
    if (active) return true
    finals = ''
    settled = false
    language = 'en'

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      })
    } catch (err) {
      const name = err instanceof DOMException ? err.name : ''
      cb.onError?.(name === 'NotAllowedError' || name === 'PermissionDeniedError' ? 'not-allowed' : 'start-failed')
      cleanup()
      return true
    }

    try {
      socket = new WebSocket(liveSocketUrl())
      socket.binaryType = 'arraybuffer'
      await new Promise<void>((resolve, reject) => {
        if (!socket) {
          reject(new Error('socket'))
          return
        }
        const timer = window.setTimeout(() => reject(new Error('live-unavailable')), 2500)
        socket.addEventListener(
          'open',
          () => {
            window.clearTimeout(timer)
            resolve()
          },
          { once: true },
        )
        socket.addEventListener(
          'error',
          () => {
            window.clearTimeout(timer)
            reject(new Error('live-unavailable'))
          },
          { once: true },
        )
      })
    } catch {
      cleanup()
      return false
    }

    socket.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return
      let msg: {
        type?: string
        transcript?: string
        is_final?: boolean
        speech_final?: boolean
        language?: string
        detail?: string
      }
      try {
        msg = JSON.parse(ev.data)
      } catch {
        return
      }
      if (msg.type === 'ready') return
      if (msg.type === 'error') {
        cb.onError?.('stt-failed', msg.detail)
        cleanup()
        return
      }
      if (msg.type === 'utterance_end') {
        if (finals.trim()) emitFinal()
        return
      }
      if (msg.type !== 'transcript') return
      const piece = (msg.transcript || '').trim()
      language = asLang(msg.language)
      if (msg.is_final) {
        if (piece) finals = `${finals} ${piece}`.trim()
        cb.onInterim?.(finals, language)
        if (msg.speech_final && finals.trim()) emitFinal()
      } else {
        cb.onInterim?.(`${finals} ${piece}`.trim(), language)
      }
    }
    socket.onerror = () => {
      if (!settled) cb.onError?.('stt-failed')
      cleanup()
    }
    socket.onclose = () => {
      if (active && !settled && finals.trim()) emitFinal()
    }

    try {
      ctx = new AudioContext()
      await ctx.audioWorklet.addModule('/pcm-worklet.js')
      source = ctx.createMediaStreamSource(stream)
      worklet = new AudioWorkletNode(ctx, 'pcm-worklet')
      worklet.port.onmessage = (e: MessageEvent<{ pcm: ArrayBuffer; rms: number }>) => {
        cb.onLevel?.(Math.min(1, (e.data.rms || 0) * 4))
        if (socket && socket.readyState === WebSocket.OPEN) socket.send(e.data.pcm)
      }
      const mute = ctx.createGain()
      mute.gain.value = 0
      source.connect(worklet)
      worklet.connect(mute)
      mute.connect(ctx.destination)
      active = true
      cb.onStart?.()
      timer = window.setTimeout(() => stop(), MAX_MS)
      return true
    } catch {
      cleanup()
      return false
    }
  }

  const stop = () => {
    if (!active) return
    try {
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'CloseStream' }))
      }
    } catch {
      /* ignore */
    }
    window.setTimeout(() => {
      if (!settled) emitFinal()
    }, 700)
  }

  const abort = () => {
    settled = true
    cleanup()
  }

  return { start, stop, abort }
}
