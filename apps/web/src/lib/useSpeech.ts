import { useCallback, useEffect, useRef, useState } from 'react'
import { createSpeech, isSpeechSupported, type SpeechController } from './speech'
import type { LanguageCode } from './types'

export interface UseSpeechHandlers {
  /** Fires continuously with the cumulative recognized text (final + interim). */
  onInterim?: (text: string) => void
  /** Fires once when recognition ends, with the final recognized text. */
  onFinal?: (text: string) => void
}

/**
 * React hook around the Web Speech API. While listening it streams the
 * cumulative transcript via `onInterim` (so callers can show it live in an
 * editable input) and delivers the settled text via `onFinal` when the user
 * stops. Only transcript text is surfaced — no audio is captured or stored.
 */
export function useSpeech(handlers: UseSpeechHandlers | ((final: string) => void)) {
  const supported = isSpeechSupported()
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState<string | null>(null)
  const ctrlRef = useRef<SpeechController | null>(null)

  // Normalize the function-or-object form and keep latest handlers in a ref so
  // the recognition controller never needs to be re-created.
  const handlersRef = useRef<UseSpeechHandlers>({})
  handlersRef.current =
    typeof handlers === 'function' ? { onFinal: handlers } : handlers

  useEffect(() => {
    if (!supported) return
    ctrlRef.current = createSpeech({
      onStart: () => {
        setError(null)
        setInterim('')
        setListening(true)
      },
      onInterim: (txt) => {
        setInterim(txt)
        handlersRef.current.onInterim?.(txt)
      },
      onEnd: () => {
        setListening(false)
        setInterim('')
      },
      onError: (code) => {
        setListening(false)
        if (code === 'no-speech') setError(null)
        else if (code === 'not-allowed' || code === 'service-not-allowed')
          setError('denied')
        else setError(code)
      },
      onFinal: (txt) => handlersRef.current.onFinal?.(txt),
    })
    return () => ctrlRef.current?.abort()
  }, [supported])

  const start = useCallback((lang: LanguageCode) => {
    setError(null)
    ctrlRef.current?.start(lang)
  }, [])
  const stop = useCallback(() => ctrlRef.current?.stop(), [])
  const toggle = useCallback(
    (lang: LanguageCode) => {
      if (listening) stop()
      else start(lang)
    },
    [listening, start, stop],
  )

  return { supported, listening, interim, error, start, stop, toggle }
}
