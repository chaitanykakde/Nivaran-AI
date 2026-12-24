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
import { useI18n } from '../i18n/useI18n'
import type { LanguageCode } from './types'

const TTS_KEY = 'nivaran.tts'

const BCP47: Record<LanguageCode, string> = {
  en: 'en-IN',
  hi: 'hi-IN',
  mr: 'mr-IN',
}

interface TtsValue {
  supported: boolean
  enabled: boolean
  /** True while an utterance is actively being spoken. */
  speaking: boolean
  toggle: () => void
  /** Speak text in the currently selected UI language (if enabled). */
  speak: (text: string) => void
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
  return true // default on
}

/** Picks the best available voice for a BCP-47 language tag. */
function pickVoice(voices: SpeechSynthesisVoice[], tag: LanguageCode): SpeechSynthesisVoice | undefined {
  const want = BCP47[tag].toLowerCase()
  const base = tag.toLowerCase()
  return (
    voices.find((v) => v.lang?.toLowerCase() === want) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith(base + '-')) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith(base))
  )
}

export function TtsProvider({ children }: { children: ReactNode }) {
  const { lang } = useI18n()
  const supported =
    typeof window !== 'undefined' && 'speechSynthesis' in window
  const [enabled, setEnabled] = useState<boolean>(initialEnabled)
  const [speaking, setSpeaking] = useState(false)
  const voicesRef = useRef<SpeechSynthesisVoice[]>([])

  useEffect(() => {
    if (!supported) return
    const load = () => {
      voicesRef.current = window.speechSynthesis.getVoices()
    }
    load()
    window.speechSynthesis.addEventListener?.('voiceschanged', load)
    return () => window.speechSynthesis.removeEventListener?.('voiceschanged', load)
  }, [supported])

  const cancel = useCallback(() => {
    setSpeaking(false)
    if (supported) {
      try {
        window.speechSynthesis.cancel()
      } catch {
        /* ignore */
      }
    }
  }, [supported])

  const speak = useCallback(
    (text: string) => {
      if (!supported || !enabled || !text.trim()) return
      try {
        window.speechSynthesis.cancel()
        const u = new SpeechSynthesisUtterance(text)
        u.lang = BCP47[lang]
        const v = pickVoice(voicesRef.current, lang)
        if (v) u.voice = v
        u.rate = 0.98
        u.pitch = 1
        u.onstart = () => setSpeaking(true)
        u.onend = () => setSpeaking(false)
        u.onerror = () => setSpeaking(false)
        setSpeaking(true)
        window.speechSynthesis.speak(u)
      } catch {
        setSpeaking(false)
      }
    },
    [supported, enabled, lang],
  )

  const toggle = useCallback(() => {
    setEnabled((e) => {
      const next = !e
      try {
        localStorage.setItem(TTS_KEY, next ? 'on' : 'off')
      } catch {
        /* ignore */
      }
      if (!next) {
        try {
          window.speechSynthesis.cancel()
        } catch {
          /* ignore */
        }
      }
      return next
    })
  }, [])

  // Stop any speech when the language changes.
  useEffect(() => {
    cancel()
  }, [lang, cancel])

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
