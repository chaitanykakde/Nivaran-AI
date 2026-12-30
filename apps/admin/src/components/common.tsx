import { Link } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import { AlertCircle, CheckCircle2, Inbox, type LucideIcon } from 'lucide-react'
import clsx from 'clsx'
import { useToast } from '../lib/toast'

/** Eased count-up for stat numbers. Jumps instantly under reduced-motion. */
export function CountUp({ value, className }: { value: number; className?: string }) {
  const [display, setDisplay] = useState(value)
  const prev = useRef(value)

  useEffect(() => {
    const reduce =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const start = prev.current
    const end = value
    if (reduce || start === end) {
      setDisplay(end)
      prev.current = end
      return
    }
    const dur = 220
    const t0 = performance.now()
    let raf = 0
    const tick = (t: number) => {
      const p = Math.min(1, (t - t0) / dur)
      const eased = 1 - Math.pow(1 - p, 3)
      setDisplay(Math.round(start + (end - start) * eased))
      if (p < 1) raf = requestAnimationFrame(tick)
      else prev.current = end
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [value])

  return <span className={className}>{display}</span>
}

export function PageHeader({
  title,
  subtitle,
  eyebrow,
  actions,
}: {
  title: string
  subtitle?: string
  eyebrow?: string
  actions?: React.ReactNode
}) {
  return (
    <div className="console-page-heading mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {eyebrow && <div className="eyebrow mb-1.5 text-brand-600 dark:text-brand-400">{eyebrow}</div>}
        <h1 className="text-[1.6rem] font-semibold leading-tight tracking-tight text-zinc-900 dark:text-zinc-50">
          {title}
        </h1>
        {subtitle && <p className="mt-1.5 text-sm text-zinc-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-16 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-zinc-100 text-zinc-400 dark:bg-zinc-800">
        <Inbox className="h-6 w-6" />
      </div>
      <div className="text-sm font-medium text-zinc-700 dark:text-zinc-300">{title}</div>
      {hint && <div className="text-sm text-zinc-500">{hint}</div>}
    </div>
  )
}

/** Compact KPI tile used across the analytics + queue headers. */
export function StatTile({
  icon: Icon,
  label,
  value,
  hint,
  accent = 'text-zinc-600 bg-zinc-100 dark:text-zinc-300 dark:bg-zinc-500/15',
  to,
}: {
  icon: LucideIcon
  label: string
  value: number
  hint?: string
  accent?: string
  /** Page listing the cases behind this number. */
  to?: string
}) {
  const tile = (
    <div className="console-stat flex h-full flex-col p-4">
      <div className="flex items-start justify-between gap-2">
        <span className="line-clamp-2 min-h-[2.2em] text-[11px] font-semibold uppercase leading-tight tracking-eyebrow text-zinc-400">
          {label}
        </span>
        <span className={clsx('flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset ring-black/5 dark:ring-white/5', accent)}>
          <Icon className="h-[18px] w-[18px]" />
        </span>
      </div>
      <div className="mt-2 text-[28px] font-semibold leading-none tabular-nums tracking-tight text-zinc-900 dark:text-zinc-50">
        <CountUp value={value} />
      </div>
      {hint && <div className="mt-1.5 text-[11px] text-zinc-400">{hint}</div>}
    </div>
  )
  return to ? <Link to={to}>{tile}</Link> : tile
}

export function ErrorState({
  title,
  message,
  onRetry,
  retryLabel,
}: {
  title: string
  message?: string
  onRetry?: () => void
  retryLabel?: string
}) {
  return (
    <div role="alert" className="console-error-state flex flex-col items-center justify-center gap-3 py-16 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-500 dark:bg-red-500/10 dark:text-red-400">
        <AlertCircle className="h-6 w-6" />
      </div>
      <div>
        <div className="text-sm font-medium text-zinc-700 dark:text-zinc-300">{title}</div>
        {message && <div className="mt-0.5 max-w-md text-xs text-zinc-500">{message}</div>}
      </div>
      {onRetry && (
        <button onClick={onRetry} className="btn-ghost mt-1">
          {retryLabel ?? 'Retry'}
        </button>
      )}
    </div>
  )
}

export function Spinner({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="console-loading-state flex items-center justify-center gap-3 py-16 text-sm text-zinc-500">
      <div className="h-5 w-5 animate-spin rounded-full border-2 border-zinc-300 border-t-brand-600" />
      {label}
    </div>
  )
}

/** Toast that surfaces the last officer action — gives the "live" feel. */
export function ActionToast() {
  const { toast } = useToast()
  const [visible, setVisible] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!toast) return
    setVisible(true)
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => setVisible(false), 3000)
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [toast])

  if (!toast || !visible) return null
  const isError = toast.kind === 'error'
  return (
    <div className="pointer-events-none fixed bottom-6 left-1/2 z-50 -translate-x-1/2 animate-toast-in">
      <div
        className={clsx(
          'pointer-events-auto flex max-w-md items-center gap-2 rounded-xl border bg-white px-4 py-2.5 text-sm font-medium shadow-lg dark:bg-zinc-900',
          isError
            ? 'border-red-200 text-red-700 dark:border-red-500/30 dark:text-red-300'
            : 'border-green-200 text-green-700 dark:border-green-500/30 dark:text-green-300',
        )}
      >
        {isError ? <AlertCircle className="h-4 w-4 shrink-0" /> : <CheckCircle2 className="h-4 w-4 shrink-0" />}
        {toast.message}
      </div>
    </div>
  )
}
