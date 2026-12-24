// Thin wrapper around the browser Web Speech API (SpeechRecognition).
//
// PRIVACY: this uses the browser's built-in on-device/vendor speech engine via
// the standard Web Speech API. We only ever read the recognized TRANSCRIPT
// string. No audio is recorded, buffered, or uploaded by this app.

import type { LanguageCode } from './types'

export const SPEECH_LANG: Record<LanguageCode, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  mr: 'mr-IN',
}

// Minimal typings for the vendor-prefixed Web Speech API (not in lib.dom for TS).
interface SpeechRecognitionAlternativeLike {
  transcript: string
}
interface SpeechRecognitionResultLike {
  0: SpeechRecognitionAlternativeLike
  isFinal: boolean
  length: number
}
interface SpeechRecognitionResultListLike {
  length: number
  [index: number]: SpeechRecognitionResultLike
}
interface SpeechRecognitionEventLike {
  resultIndex: number
  results: SpeechRecognitionResultListLike
}
interface SpeechRecognitionErrorEventLike {
  error: string
  message?: string
}
interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  start(): void
  stop(): void
  abort(): void
  onresult: ((e: SpeechRecognitionEventLike) => void) | null
  onerror: ((e: SpeechRecognitionErrorEventLike) => void) | null
  onend: (() => void) | null
  onstart: (() => void) | null
}
type SpeechRecognitionCtor = new () => SpeechRecognitionLike

function getCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition || w.webkitSpeechRecognition || null
}

export function isSpeechSupported(): boolean {
  return getCtor() !== null
}

export interface SpeechCallbacks {
  onInterim?: (text: string) => void
  onFinal: (text: string) => void
  onError?: (code: string, message?: string) => void
  onStart?: () => void
  onEnd?: () => void
}

export interface SpeechController {
  start: (lang: LanguageCode) => void
  stop: () => void
  abort: () => void
}

/**
 * Creates a reusable speech controller. One active recognition at a time.
 * Accumulates finalized segments and emits them on stop via onFinal.
 */
export function createSpeech(cb: SpeechCallbacks): SpeechController {
  const Ctor = getCtor()
  let rec: SpeechRecognitionLike | null = null
  let finalText = ''
  let active = false

  const start = (lang: LanguageCode) => {
    if (!Ctor) {
      cb.onError?.('not-supported', 'SpeechRecognition unavailable')
      return
    }
    if (active) return
    finalText = ''
    rec = new Ctor()
    rec.lang = SPEECH_LANG[lang]
    rec.continuous = true
    rec.interimResults = true
    rec.maxAlternatives = 1

    rec.onstart = () => {
      active = true
      cb.onStart?.()
    }
    rec.onresult = (e) => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        const txt = res[0]?.transcript ?? ''
        if (res.isFinal) finalText += txt
        else interim += txt
      }
      cb.onInterim?.((finalText + interim).trim())
    }
    rec.onerror = (e) => {
      cb.onError?.(e.error, e.message)
    }
    rec.onend = () => {
      active = false
      cb.onEnd?.()
      const out = finalText.trim()
      if (out) cb.onFinal(out)
    }

    try {
      rec.start()
    } catch (err) {
      cb.onError?.('start-failed', err instanceof Error ? err.message : undefined)
    }
  }

  const stop = () => {
    try {
      rec?.stop()
    } catch {
      /* no-op */
    }
  }

  const abort = () => {
    try {
      finalText = ''
      rec?.abort()
    } catch {
      /* no-op */
    }
  }

  return { start, stop, abort }
}
