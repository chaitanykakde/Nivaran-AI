import { departmentRoleLabel } from '../lib/officerLabels'
import { useEffect, useRef, useState } from 'react'
import { NavLink, useNavigate, useLocation } from 'react-router-dom'
import clsx from 'clsx'
import {
  Archive,
  LayoutDashboard,
  Activity,
  FileWarning,
  Layers,
  ScrollText,
  Settings,
  Moon,
  Sun,
  Search,
  Globe,
  Menu,
  X,
  Check,
  ChevronDown,
  LogOut,
  ShieldCheck,
  Bell,
  SlidersHorizontal,
} from 'lucide-react'
import { useTheme } from '../lib/theme'
import { useI18n, LANGS } from '../i18n'
import type { Lang } from '../i18n'
import { useAuth } from '../lib/auth'

/** Friendly "helping hand" mark — matches the citizen app's app mark. */
function NivaranMark({ className }: { className?: string }) {
  return <img src="/nivaran-mark.png" alt="" className={className} />
}

function Brand() {
  const { t } = useI18n()
  return (
    <div className="flex items-center gap-3 px-2 pt-1">
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-700 text-white">
        <NivaranMark className="h-10 w-10" />
      </div>
      <div className="min-w-0 leading-tight">
        <div className="text-[13px] font-semibold leading-snug text-zinc-900 dark:text-zinc-100">
          {t.app.org}
        </div>
        <div className="truncate text-xs text-zinc-500">{t.app.orgLocal}</div>
        <div className="mt-0.5 truncate text-[11px] font-medium text-brand-600 dark:text-brand-400">
          {t.app.name} · {t.app.console}
        </div>
      </div>
    </div>
  )
}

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
      onClick={onClick}
      className={({ isActive }) =>
        clsx(
          'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition duration-150',
          isActive
            ? 'bg-brand-50 text-brand-800'
            : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800/70 dark:hover:text-zinc-200',
        )
      }
    >
      <Icon className="h-[18px] w-[18px]" />
      {label}
    </NavLink>
  )
}

function UserCard() {
  const { t } = useI18n()
  const { session, isSuperAdmin, isReadOnly, logout } = useAuth()
  const navigate = useNavigate()
  if (!session) return null
  return (
    <div className="rounded-xl border border-zinc-200 bg-zinc-50 p-3 dark:border-zinc-800 dark:bg-zinc-900/60">
      <div className="flex items-center gap-2">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-100 text-[11px] font-bold uppercase text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
          {session.username.replace(/[^a-z0-9]/gi, '').slice(0, 2) || 'OF'}
        </span>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-xs font-semibold text-zinc-800 dark:text-zinc-200">
            {session.username}
          </div>
          <div className="flex items-center gap-1 text-[11px] text-zinc-500">
            <ShieldCheck className="h-3 w-3" />
            {isSuperAdmin ? `${t.live.superAdmin}${isReadOnly ? ` · ${t.live.readOnly}` : ''}` : session?.role === 'RESOLVING_OFFICER' ? 'Addressal Officer (Central Desk)' : departmentRoleLabel(session?.department_level)}
          </div>
        </div>
      </div>
      <NavLink to="/accounts" className="mt-2 block text-center text-xs font-medium text-brand-700">Switch account</NavLink>
      <button
        onClick={() => { logout(); navigate('/accounts', { replace: true }) }}
        className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2 py-1.5 text-xs font-medium text-zinc-600 transition hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:bg-zinc-800"
      >
        <LogOut className="h-3.5 w-3.5" />
        {t.live.logout}
      </button>
    </div>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  const { isSuperAdmin } = useAuth()
  return (
    <div className="flex h-full flex-col gap-6 p-4">
      <Brand />

      <nav className="flex flex-col gap-1">
        <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          {t.nav.sectionMain}
        </div>
        <NavItem to="/dashboard" icon={LayoutDashboard} label={t.nav.dashboard} onClick={onNavigate} />
        {isSuperAdmin && <NavItem to="/system-telemetry" icon={Activity} label="System Telemetry & Cost" onClick={onNavigate} />}
        <NavItem to="/incidents" icon={Layers} label={t.nav.incidents} onClick={onNavigate} />
        <div className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          {t.nav.sectionManage}
        </div>
        <NavItem to="/grievances" icon={FileWarning} label={t.nav.grievances} onClick={onNavigate} />
        <NavItem to="/cases" icon={Archive} label={t.nav.cases} onClick={onNavigate} />
        <NavItem to="/activity" icon={ScrollText} label={t.nav.logs} onClick={onNavigate} />
        <NavItem to="/escalations" icon={Bell} label="Follow-up" onClick={onNavigate} />
        <NavItem to="/policies" icon={SlidersHorizontal} label="Policy updates" onClick={onNavigate} />
        <NavItem to="/settings" icon={Settings} label={t.nav.settings} onClick={onNavigate} />
      </nav>

      <div className="mt-auto">
        <UserCard />
      </div>
    </div>
  )
}

/** Compact language menu — globe + current language, opens a small popover. */
function LangMenu() {
  const { lang, setLang, t } = useI18n()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const current = LANGS.find((l) => l.code === lang) ?? LANGS[0]

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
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
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-sm font-medium text-zinc-700 transition hover:bg-zinc-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:bg-zinc-800"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={t.topbar.language}
        title={t.topbar.language}
      >
        <Globe className="h-4 w-4 text-zinc-400" />
        <span className="hidden sm:inline">{current.label}</span>
        <ChevronDown className="h-3.5 w-3.5 text-zinc-400" />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full z-30 mt-1.5 w-40 animate-fade-in overflow-hidden rounded-xl border border-zinc-200 bg-white p-1 shadow-lg dark:border-zinc-800 dark:bg-zinc-900"
        >
          {LANGS.map((l) => (
            <button
              key={l.code}
              role="menuitemradio"
              aria-checked={lang === l.code}
              onClick={() => {
                setLang(l.code as Lang)
                setOpen(false)
              }}
              className={clsx(
                'flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-sm transition',
                lang === l.code
                  ? 'bg-brand-50 font-medium text-brand-700 dark:bg-brand-500/15 dark:text-brand-300'
                  : 'text-zinc-700 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-zinc-800',
              )}
            >
              {l.label}
              {lang === l.code && <Check className="h-4 w-4" />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Topbar({ onMenu, menuOpen }: { onMenu: () => void; menuOpen: boolean }) {
  const { theme, toggle } = useTheme()
  const { t } = useI18n()
  const navigate = useNavigate()
  const location = useLocation()
  const [q, setQ] = useState('')

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const term = q.trim()
    if (/^#?GRV-\d{4}-\d+$/i.test(term)) {
      navigate(`/grievances/${encodeURIComponent(term.replace(/^#/, '').toUpperCase())}`)
      return
    }
    if (/^#?INC-/i.test(term) || location.pathname.startsWith('/incidents')) {
      const cleaned = term.replace(/^#/, '')
      navigate(cleaned ? `/incidents?q=${encodeURIComponent(cleaned)}` : '/incidents')
      return
    }
    navigate(term ? `/grievances?q=${encodeURIComponent(term)}` : '/grievances')
  }

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-zinc-200 bg-white px-4 dark:border-zinc-800 dark:bg-zinc-950/70">
      <button
        onClick={onMenu}
        className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800 lg:hidden"
        aria-label="Menu"
        aria-haspopup="dialog"
        aria-expanded={menuOpen}
        aria-controls="console-mobile-navigation"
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
        {/* Live-data indicator — this console reads the live officer backend. */}
        <span
          className="hidden items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-2 text-xs font-medium text-zinc-600 sm:flex dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300"
          title={t.settings.live}
        >
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400/70" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
          </span>
          {t.settings.live}
        </span>
        <LangMenu />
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
  const { pathname } = useLocation()
  const mobileDialog = useRef<HTMLDialogElement>(null)
  const menuTrigger = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (!mobileOpen) return
    const dialog = mobileDialog.current
    dialog?.showModal()
    const desktop = window.matchMedia('(min-width: 1024px)')
    const closeOnDesktop = () => { if (desktop.matches) setMobileOpen(false) }
    desktop.addEventListener('change', closeOnDesktop)
    return () => {
      desktop.removeEventListener('change', closeOnDesktop)
      dialog?.close()
      menuTrigger.current?.focus()
    }
  }, [mobileOpen])

  return (
    <div className="console-shell flex h-full">
      <a href="#console-main" className="console-skip-link">Skip to content</a>
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900 lg:block">
        <Sidebar />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <dialog ref={mobileDialog} id="console-mobile-navigation" className="console-mobile-drawer" aria-label="Navigation"
          onCancel={(event) => { event.preventDefault(); setMobileOpen(false) }}
          onClick={(event) => { if (event.target === event.currentTarget) setMobileOpen(false) }}>
          <aside className="relative">
            <button
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-lg p-2 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              aria-label="Close"
            >
              <X className="h-5 w-5" />
            </button>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </dialog>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar menuOpen={mobileOpen} onMenu={() => { menuTrigger.current = document.activeElement as HTMLElement; setMobileOpen(true) }} />
        <main id="console-main" tabIndex={-1} className="flex-1 overflow-y-auto">
          <div
            key={pathname}
            className="mx-auto w-full max-w-[1400px] animate-fade-in p-4 sm:p-6 lg:p-8"
          >
            {children}
          </div>
        </main>
      </div>
    </div>
  )
}
