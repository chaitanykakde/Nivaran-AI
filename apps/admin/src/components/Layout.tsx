import { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import {
  LayoutDashboard,
  FileWarning,
  Layers,
  Settings,
  Moon,
  Sun,
  Search,
  Languages,
  Menu,
  X,
  ShieldCheck,
  FlaskConical,
} from 'lucide-react'
import { useTheme } from '../lib/theme'
import { useI18n, LANGS } from '../i18n'
import type { Lang } from '../i18n'
import { IS_DEMO } from '../lib/adminApi'

function NavItem({
  to,
  icon: Icon,
  label,
  onClick,
}: {
  to: string
  icon: typeof LayoutDashboard
  label: string
  onClick?: () => void
}) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      onClick={onClick}
      className={({ isActive }) =>
        clsx(
          'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
          isActive
            ? 'bg-brand-600 text-white shadow-sm'
            : 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800/70 dark:hover:text-zinc-200',
        )
      }
    >
      <Icon className="h-[18px] w-[18px]" />
      {label}
    </NavLink>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  return (
    <div className="flex h-full flex-col gap-6 p-4">
      <div className="flex items-center gap-2.5 px-2 pt-1">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white shadow-sm">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div className="leading-tight">
          <div className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{t.app.name}</div>
          <div className="text-xs text-zinc-500">{t.app.console}</div>
        </div>
      </div>

      <nav className="flex flex-col gap-1">
        <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          {t.nav.sectionMain}
        </div>
        <NavItem to="/" icon={LayoutDashboard} label={t.nav.dashboard} onClick={onNavigate} />
        <div className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          {t.nav.sectionManage}
        </div>
        <NavItem to="/grievances" icon={FileWarning} label={t.nav.grievances} onClick={onNavigate} />
        <NavItem to="/incidents" icon={Layers} label={t.nav.incidents} onClick={onNavigate} />
        <NavItem to="/settings" icon={Settings} label={t.nav.settings} onClick={onNavigate} />
      </nav>

      <div className="mt-auto">
        {IS_DEMO && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
            <div className="mb-1 flex items-center gap-1.5 font-semibold">
              <FlaskConical className="h-3.5 w-3.5" />
              {t.app.demoData}
            </div>
            {t.app.demoDataNote}
          </div>
        )}
      </div>
    </div>
  )
}

function LangSwitcher() {
  const { lang, setLang, t } = useI18n()
  return (
    <div
      className="flex items-center gap-0.5 rounded-lg border border-zinc-200 bg-white p-0.5 dark:border-zinc-800 dark:bg-zinc-900"
      role="group"
      aria-label={t.topbar.language}
    >
      <Languages className="ml-1.5 mr-0.5 h-4 w-4 text-zinc-400" />
      {LANGS.map((l) => (
        <button
          key={l.code}
          onClick={() => setLang(l.code as Lang)}
          className={clsx(
            'rounded-md px-2 py-1 text-xs font-medium transition',
            lang === l.code
              ? 'bg-brand-600 text-white'
              : 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800',
          )}
          aria-pressed={lang === l.code}
          title={l.label}
        >
          {l.short}
        </button>
      ))}
    </div>
  )
}

function Topbar({ onMenu }: { onMenu: () => void }) {
  const { theme, toggle } = useTheme()
  const { t } = useI18n()
  const navigate = useNavigate()
  const [q, setQ] = useState('')

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const term = q.trim()
    navigate(term ? `/grievances?q=${encodeURIComponent(term)}` : '/grievances')
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-zinc-200 bg-white/80 px-4 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/70">
      <button
        onClick={onMenu}
        className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800 lg:hidden"
        aria-label="Menu"
      >
        <Menu className="h-5 w-5" />
      </button>

      <form onSubmit={submit} className="relative hidden max-w-md flex-1 sm:block">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={t.topbar.searchPlaceholder}
          className="input w-full pl-9"
          aria-label={t.filters.search}
        />
      </form>

      <div className="ml-auto flex items-center gap-2">
        <LangSwitcher />
        <button
          onClick={toggle}
          className="rounded-lg border border-zinc-200 bg-white p-2 text-zinc-600 transition hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
          aria-label={t.topbar.theme}
          title={t.topbar.theme}
        >
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </div>
    </header>
  )
}

export default function Layout({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false)

  return (
    <div className="flex h-full">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900 lg:block">
        <Sidebar />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-zinc-900/50 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="absolute left-0 top-0 h-full w-72 border-r border-zinc-200 bg-white shadow-xl dark:border-zinc-800 dark:bg-zinc-900">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              aria-label="Close"
            >
              <X className="h-5 w-5" />
            </button>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setMobileOpen(true)} />
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1400px] animate-fade-in p-4 sm:p-6 lg:p-8">
            {children}
          </div>
        </main>
      </div>
    </div>
  )
}
