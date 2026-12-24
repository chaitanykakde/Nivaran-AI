import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import type { LanguageCode } from '../lib/types'
import { STRINGS, type StringKey } from './strings'

// (useCallback is re-exported from react below to keep imports tidy)

interface I18nValue {
  lang: LanguageCode
  setLang: (l: LanguageCode) => void
  t: (key: StringKey) => string
}

const I18nContext = createContext<I18nValue | null>(null)
const LANG_KEY = 'nivaran.lang'

function initialLang(): LanguageCode {
  const saved = typeof localStorage !== 'undefined' ? localStorage.getItem(LANG_KEY) : null
  if (saved === 'en' || saved === 'hi' || saved === 'mr') return saved
  return 'en'
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<LanguageCode>(initialLang)

  const setLang = useCallback((l: LanguageCode) => {
    setLangState(l)
    try {
      localStorage.setItem(LANG_KEY, l)
    } catch {
      /* ignore */
    }
    document.documentElement.lang = l
  }, [])

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const t = useCallback(
    (key: StringKey) => STRINGS[lang][key] ?? STRINGS.en[key] ?? key,
    [lang],
  )

  const value = useMemo<I18nValue>(() => ({ lang, setLang, t }), [lang, setLang, t])
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): I18nValue {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n must be used within I18nProvider')
  return ctx
}
