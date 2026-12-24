import { useI18n } from '../i18n/useI18n'
import { LANGUAGES } from '../i18n/strings'
import { useTheme } from '../theme/useTheme'
import { MoonIcon, SunIcon } from './icons'
import type { LanguageCode } from '../lib/types'

export type Tab = 'report' | 'status'

export function Header({
  tab,
  onTab,
}: {
  tab: Tab
  onTab: (t: Tab) => void
}) {
  const { t, lang, setLang } = useI18n()
  const { theme, toggle } = useTheme()

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200/70 bg-white/80 backdrop-blur-md dark:border-slate-800/70 dark:bg-slate-950/80">
      <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-2.5">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-brand-600 to-brand-800 text-white shadow-soft">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 6a3 3 0 0 1 3 3v3a3 3 0 0 1-6 0V9a3 3 0 0 1 3-3Z" fill="currentColor" />
              <path
                d="M7 12a5 5 0 0 0 10 0M12 17v3M9 20h6"
                stroke="#6ce4c3"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </span>
          <div className="leading-tight">
            <div className="text-[15px] font-extrabold tracking-tight">{t('appName')}</div>
            <div className="hidden text-[11px] text-slate-500 dark:text-slate-400 sm:block">
              {t('tagline')}
            </div>
          </div>
        </div>

        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          {/* Tabs */}
          <nav className="hidden rounded-xl bg-slate-100 p-1 dark:bg-slate-900 sm:flex">
            <TabButton active={tab === 'report'} onClick={() => onTab('report')}>
              {t('navReport')}
            </TabButton>
            <TabButton active={tab === 'status'} onClick={() => onTab('status')}>
              {t('navStatus')}
            </TabButton>
          </nav>

          {/* Language */}
          <label className="sr-only" htmlFor="lang-select">
            Language
          </label>
          <select
            id="lang-select"
            value={lang}
            onChange={(e) => setLang(e.target.value as LanguageCode)}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs font-semibold text-slate-700 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.native}
              </option>
            ))}
          </select>

          {/* Theme */}
          <button
            type="button"
            onClick={toggle}
            aria-label={theme === 'dark' ? t('lightMode') : t('darkMode')}
            className="grid h-9 w-9 place-items-center rounded-lg border border-slate-300 bg-white text-slate-600 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
          </button>
        </div>
      </div>

      {/* Mobile tabs */}
      <div className="mx-auto flex max-w-3xl gap-1 px-4 pb-2 sm:hidden">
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
