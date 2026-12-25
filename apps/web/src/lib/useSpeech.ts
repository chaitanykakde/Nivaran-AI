import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'
import {
  createLiveSpeech,
  createRecorder,
  isSpeechSupported,
  type LiveSpeechController,
  type RecorderController,
} from './speech'
import type { LanguageCode } from './types'

export interface UseSpeechHandlers {
  /** Live words while the citizen is still speaking. */
  onInterim?: (text: string, language: LanguageCode) => void
  /** Fires when speech ends (pause or tap-to-stop). */
  onFinal?: (text: string, language: LanguageCode) => void
}

/**
 * Live Deepgram transcription. Interim text streams into the input as the
 * citizen speaks; a pause finishes the turn. Falls back to clip STT if the
 * live socket is unavailable. Language is detected automatically.
 */
export function useSpeech(handlers: UseSpeechHandlers | ((final: string) => void)) {
  const supported = isSpeechSupported()
  const [listening, setListening] = useState(false)
  const [processing, setProcessing] = useState(false)
  const [level, setLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const liveRef = useRef<LiveSpeechController | null>(null)
  const recRef = useRef<RecorderController | null>(null)
  const modeRef = useRef<'live' | 'clip' | null>(null)
  const stoppingRef = useRef(false)

  const handlersRef = useRef<UseSpeechHandlers>({})
  handlersRef.current =
    typeof handlers === 'function' ? { onFinal: (txt) => handlers(txt) } : handlers

  useEffect(() => {
    if (!supported) return
    recRef.current = createRecorder({
      onStart: () => {
        setError(null)
        setListening(true)
      },
      onError: (code) => {
        setListening(false)
        setProcessing(false)
        if (code === 'not-allowed' || code === 'service-not-allowed') setError('denied')
        else setError(code)
      },
    })
    return () => {
      liveRef.current?.abort()
      recRef.current?.abort()
    }
  }, [supported])

  const finishClip = useCallback(async () => {
    if (stoppingRef.current) return
    stoppingRef.current = true
    setListening(false)
    setProcessing(true)
    try {
      const blob = await recRef.current?.stop()
      if (!blob) {
        setError('empty')
        return
      }
      const result = await api.transcribe(blob)
      handlersRef.current.onFinal?.(result.transcript, result.language)
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) setError('empty')
      else setError('stt-failed')
    } finally {
      setProcessing(false)
      stoppingRef.current = false
      modeRef.current = null
    }
  }, [])

  const start = useCallback(async () => {
    setError(null)
    liveRef.current = createLiveSpeech({
      onStart: () => {
        setListening(true)
        setProcessing(false)
      },
      onInterim: (text, language) => handlersRef.current.onInterim?.(text, language),
      onLevel: (n) => setLevel(n),
      onFinal: (text, language) => {
        setListening(false)
        setProcessing(false)
        setLevel(0)
        modeRef.current = null
        handlersRef.current.onFinal?.(text, language)
      },
      onError: (code) => {
        setListening(false)
        setProcessing(false)
        setLevel(0)
        modeRef.current = null
        if (code === 'not-allowed' || code === 'service-not-allowed') setError('denied')
        else if (code === 'empty') setError('empty')
        else setError(code === 'stt-failed' ? 'stt-failed' : code)
      },
    })
    const liveOk = await liveRef.current.start()
    if (liveOk) {
      modeRef.current = 'live'
      return
    }
    modeRef.current = 'clip'
    await recRef.current?.start()
  }, [])

  const stop = useCallback(() => {
    if (modeRef.current === 'live') {
      setProcessing(true)
      liveRef.current?.stop()
      return
    }
    void finishClip()
  }, [finishClip])

  const toggle = useCallback(() => {
    if (processing) return
    if (listening) stop()
    else void start()
  }, [listening, processing, start, stop])

  return { supported, listening, processing, level, error, start, stop, toggle }
}
