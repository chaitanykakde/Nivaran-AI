import { useI18n } from '../i18n/useI18n'
import { useTheme } from '../theme/useTheme'
import { useTts } from '../lib/useTts'
import { useAuth } from '../auth/AuthContext'
import {
  HandIcon,
  MoonIcon,
  SpeakerIcon,
  SpeakerMuteIcon,
  SunIcon,
  UserIcon,
} from './icons'

export type Tab = 'report' | 'status' | 'account'

export function Header({ tab, onTab }: { tab: Tab; onTab: (t: Tab) => void }) {
  const { t } = useI18n()
  const { theme, toggle } = useTheme()
  const tts = useTts()
  const { isAuthenticated } = useAuth()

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
            <TabButton active={tab === 'account'} onClick={() => onTab('account')}>
              {t('navAccount')}
            </TabButton>
          </nav>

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

          {/* Account entry point (always visible — mobile + desktop) */}
          <button
            type="button"
            onClick={() => onTab('account')}
            aria-current={tab === 'account' ? 'page' : undefined}
            aria-label={t('navAccount')}
            title={t('navAccount')}
            className={[
              'grid h-9 w-9 place-items-center rounded-lg border transition',
              tab === 'account' || isAuthenticated
                ? 'border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 dark:border-brand-900 dark:bg-brand-950/50 dark:text-brand-300'
                : 'border-slate-300 bg-white text-slate-500 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 dark:hover:bg-slate-800',
            ].join(' ')}
          >
            <UserIcon width={18} height={18} />
          </button>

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
        <TabButton active={tab === 'account'} onClick={() => onTab('account')} full>
          {t('navAccount')}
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
