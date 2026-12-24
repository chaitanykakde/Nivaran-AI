import { useCallback, useEffect, useRef, useState } from 'react'
import { createSpeech, isSpeechSupported, type SpeechController } from './speech'
import type { LanguageCode } from './types'

/**
 * React hook around the Web Speech API. Emits the final transcript via the
 * `onResult` callback when the user stops speaking. Only transcript text is
 * surfaced — no audio is captured or stored.
 */
export function useSpeech(onResult: (text: string) => void) {
  const supported = isSpeechSupported()
  const [listening, setListening] = useState(false)
  const [interim, setInterim] = useState('')
  const [error, setError] = useState<string | null>(null)
  const ctrlRef = useRef<SpeechController | null>(null)
  const onResultRef = useRef(onResult)
  onResultRef.current = onResult

  useEffect(() => {
    if (!supported) return
    ctrlRef.current = createSpeech({
      onStart: () => {
        setError(null)
        setInterim('')
        setListening(true)
      },
      onInterim: (txt) => setInterim(txt),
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
      onFinal: (txt) => onResultRef.current(txt),
    })
    return () => ctrlRef.current?.abort()
  }, [supported])

  const start = useCallback(
    (lang: LanguageCode) => {
      setError(null)
      ctrlRef.current?.start(lang)
    },
    [],
  )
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
