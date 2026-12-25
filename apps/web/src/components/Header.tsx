import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { LANGUAGES } from '../i18n/strings'
import { useTheme } from '../theme/useTheme'
import { useTts } from '../lib/useTts'
import {
  ChevronDownIcon,
  CheckIcon,
  GlobeIcon,
  HandIcon,
  MoonIcon,
  SpeakerIcon,
  SpeakerMuteIcon,
  SunIcon,
} from './icons'
import type { LanguageCode } from '../lib/types'

export type Tab = 'report' | 'status'

export function Header({ tab, onTab }: { tab: Tab; onTab: (t: Tab) => void }) {
  const { t } = useI18n()
  const { theme, toggle } = useTheme()
  const tts = useTts()

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur-md transition-colors duration-200 dark:border-slate-800 dark:bg-slate-950/85">
      <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-3 sm:px-6">
        {/* Brand / identity */}
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-600 text-white shadow-soft">
            <HandIcon width={22} height={22} strokeWidth={1.7} />
          </span>
          <div className="min-w-0 leading-tight">
            <div className="truncate text-[13px] font-extrabold tracking-tight text-slate-900 sm:text-[15px] dark:text-white">
              {t('orgName')}
            </div>
            <div className="truncate text-[11px] font-medium text-slate-500 dark:text-slate-400">
              {t('portalName')}
            </div>
          </div>
        </div>

        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          {/* Tabs (desktop) */}
          <nav className="hidden rounded-xl bg-slate-100 p-1 dark:bg-slate-900 sm:flex">
            <TabButton active={tab === 'report'} onClick={() => onTab('report')}>
              {t('navReport')}
            </TabButton>
            <TabButton active={tab === 'status'} onClick={() => onTab('status')}>
              {t('navStatus')}
            </TabButton>
          </nav>

          <LanguageMenu />

          {/* Read-aloud toggle */}
          {tts.supported && (
            <button
              type="button"
              onClick={tts.toggle}
              aria-pressed={tts.enabled}
              aria-label={tts.enabled ? 'Read aloud: on' : 'Read aloud: off'}
              title={tts.enabled ? 'Read aloud: on' : 'Read aloud: off'}
              className={[
                'grid h-9 w-9 place-items-center rounded-lg border transition',
                tts.enabled
                  ? 'border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 dark:border-brand-900 dark:bg-brand-950/50 dark:text-brand-300'
                  : 'border-slate-300 bg-white text-slate-500 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800',
              ].join(' ')}
            >
              {tts.enabled ? (
                <SpeakerIcon width={18} height={18} />
              ) : (
                <SpeakerMuteIcon width={18} height={18} />
              )}
            </button>
          )}

          {/* Theme */}
          <button
            type="button"
            onClick={toggle}
            aria-label={theme === 'dark' ? t('lightMode') : t('darkMode')}
            className="grid h-9 w-9 place-items-center rounded-lg border border-slate-300 bg-white text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {theme === 'dark' ? <SunIcon width={18} height={18} /> : <MoonIcon width={18} height={18} />}
          </button>
        </div>
      </div>

      {/* Tabs (mobile) */}
      <div className="mx-auto flex max-w-6xl gap-1 px-4 pb-2 sm:hidden">
        <TabButton active={tab === 'report'} onClick={() => onTab('report')} full>
          {t('navReport')}
        </TabButton>
        <TabButton active={tab === 'status'} onClick={() => onTab('status')} full>
          {t('navStatus')}
        </TabButton>
      </div>
    </header>
  )
}

/** Compact language picker — a button that opens a small popover menu. */
function LanguageMenu() {
  const { t, lang, setLang } = useI18n()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement | null>(null)
  const current = LANGUAGES.find((l) => l.code === lang) ?? LANGUAGES[0]

  useEffect(() => {
    if (!open) return
    function onDoc(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={t('langMenuLabel')}
        className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
      >
        <GlobeIcon width={16} height={16} />
        <span className="min-w-[2.5rem] text-left">{current.native}</span>
        <ChevronDownIcon
          width={14}
          height={14}
          className={`transition-transform ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div
          role="menu"
          className="animate-popin absolute right-0 z-40 mt-2 w-44 overflow-hidden rounded-xl border border-slate-200 bg-white p-1 shadow-soft dark:border-slate-700 dark:bg-slate-900"
        >
          <div className="px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
            {t('langMenuLabel')}
          </div>
          {LANGUAGES.map((l) => {
            const active = l.code === lang
            return (
              <button
                key={l.code}
                type="button"
                role="menuitemradio"
                aria-checked={active}
                onClick={() => {
                  setLang(l.code as LanguageCode)
                  setOpen(false)
                }}
                className={[
                  'flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-sm font-medium transition',
                  active
                    ? 'bg-brand-50 text-brand-700 dark:bg-brand-950/50 dark:text-brand-300'
                    : 'text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800',
                ].join(' ')}
              >
                <span>
                  {l.native}
                  <span className="ml-1.5 text-xs text-slate-400">{l.label}</span>
                </span>
                {active && <CheckIcon width={16} height={16} className="text-brand-600 dark:text-brand-400" />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

function TabButton({
  active,
  onClick,
  children,
  full,
}: {
  active: boolean
  onClick: () => void
  children: React.ReactNode
  full?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? 'page' : undefined}
      className={[
        'rounded-lg px-3 py-1.5 text-sm font-semibold transition',
        full ? 'flex-1' : '',
        active
          ? 'bg-white text-brand-700 shadow-sm dark:bg-slate-800 dark:text-brand-300'
          : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100',
      ].join(' ')}
    >
      {children}
    </button>
  )
}
