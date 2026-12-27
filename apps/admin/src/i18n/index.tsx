import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  DICTIONARIES,
  LANGS,
  PRIORITY_LABELS,
  PRIVACY_LABELS,
  STATUS_LABELS,
  type Dict,
  type Lang,
} from './dictionary'
import type { GrievanceStatus, Priority, PrivacyMode } from '../lib/types'

interface I18nValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: Dict
  statusLabel: (s: GrievanceStatus) => string
  priorityLabel: (p: Priority) => string
  privacyLabel: (p: PrivacyMode) => string
}

const Ctx = createContext<I18nValue | null>(null)
const KEY = 'nivaran-admin-lang'

function initialLang(): Lang {
  try {
    const stored = localStorage.getItem(KEY) as Lang | null
    if (stored && LANGS.some((l) => l.code === stored)) return stored
  } catch {
    /* ignore */
  }
  return 'en'
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang)

  useEffect(() => {
    document.documentElement.lang = lang
    try {
      localStorage.setItem(KEY, lang)
    } catch {
      /* ignore */
    }
  }, [lang])

  const setLang = useCallback((l: Lang) => setLangState(l), [])

  const value = useMemo<I18nValue>(() => {
    return {
      lang,
      setLang,
      t: DICTIONARIES[lang],
      statusLabel: (s) => STATUS_LABELS[lang][s],
      priorityLabel: (p) => PRIORITY_LABELS[lang][p],
      privacyLabel: (p) => PRIVACY_LABELS[lang][p],
    }
  }, [lang, setLang])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useI18n(): I18nValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useI18n must be used within I18nProvider')
  return v
}

export { LANGS }
export type { Lang }
