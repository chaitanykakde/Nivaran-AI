import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { api } from './api'
import { detectLang } from './detectLang'
import type { LanguageCode } from './types'

const TTS_KEY = 'nivaran.tts'

interface TtsValue {
  supported: boolean
  enabled: boolean
  speaking: boolean
  toggle: () => void
  speak: (text: string, language?: LanguageCode) => void
  cancel: () => void
}

const TtsContext = createContext<TtsValue | null>(null)

function initialEnabled(): boolean {
  try {
    const saved = localStorage.getItem(TTS_KEY)
    if (saved === 'on') return true
    if (saved === 'off') return false
  } catch {
    /* ignore */
  }
  return true
}

export function TtsProvider({ children }: { children: ReactNode }) {
  const supported = typeof window !== 'undefined' && typeof Audio !== 'undefined'
  const [enabled, setEnabled] = useState<boolean>(initialEnabled)
  const [speaking, setSpeaking] = useState(false)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const urlRef = useRef<string | null>(null)
  const genRef = useRef(0)

  const cancel = useCallback(() => {
    genRef.current += 1
    setSpeaking(false)
    const audio = audioRef.current
    if (audio) {
      try {
        audio.pause()
        audio.src = ''
      } catch {
        /* ignore */
      }
    }
    if (urlRef.current) {
      URL.revokeObjectURL(urlRef.current)
      urlRef.current = null
    }
  }, [])

  const speak = useCallback(
    (text: string, language?: LanguageCode) => {
      if (!supported || !enabled || !text.trim()) return
      const lang = detectLang(text, language)
      cancel()
      const gen = genRef.current
      setSpeaking(true)
      void api
        .synthesize(text, lang)
        .then((blob) => {
          if (gen !== genRef.current) return
          const url = URL.createObjectURL(blob)
          urlRef.current = url
          const audio = new Audio(url)
          audioRef.current = audio
          audio.onended = () => {
            if (gen === genRef.current) setSpeaking(false)
            if (urlRef.current === url) {
              URL.revokeObjectURL(url)
              urlRef.current = null
            }
          }
          audio.onerror = () => {
            if (gen === genRef.current) setSpeaking(false)
          }
          return audio.play()
        })
        .catch(() => {
          if (gen === genRef.current) setSpeaking(false)
        })
    },
    [supported, enabled, cancel],
  )

  const toggle = useCallback(() => {
    setEnabled((e) => {
      const next = !e
      try {
        localStorage.setItem(TTS_KEY, next ? 'on' : 'off')
      } catch {
        /* ignore */
      }
      if (!next) cancel()
      return next
    })
  }, [cancel])

  useEffect(() => () => cancel(), [cancel])

  const value = useMemo<TtsValue>(
    () => ({ supported, enabled, speaking, toggle, speak, cancel }),
    [supported, enabled, speaking, toggle, speak, cancel],
  )
  return <TtsContext.Provider value={value}>{children}</TtsContext.Provider>
}

export function useTts(): TtsValue {
  const ctx = useContext(TtsContext)
  if (!ctx) throw new Error('useTts must be used within TtsProvider')
  return ctx
}
