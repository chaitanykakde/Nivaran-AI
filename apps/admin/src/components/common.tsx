import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Inbox } from 'lucide-react'
import { useStore } from '../lib/store'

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
    const dur = 650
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
  actions,
}: {
  title: string
  subtitle?: string
  actions?: React.ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
          {title}
        </h1>
        {subtitle && <p className="mt-1 text-sm text-zinc-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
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

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-sm text-zinc-500">
      <div className="h-5 w-5 animate-spin rounded-full border-2 border-zinc-300 border-t-brand-600" />
      {label}
    </div>
  )
}

/** Toast that surfaces the store's last action — gives the "live" feel. */
export function ActionToast() {
  const { lastAction } = useStore()
  const [visible, setVisible] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!lastAction) return
    setVisible(true)
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => setVisible(false), 2600)
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [lastAction])

  if (!lastAction || !visible) return null
  return (
    <div className="pointer-events-none fixed bottom-6 left-1/2 z-50 -translate-x-1/2 animate-toast-in">
      <div className="pointer-events-auto flex items-center gap-2 rounded-xl border border-green-200 bg-white px-4 py-2.5 text-sm font-medium text-green-700 shadow-lg dark:border-green-500/30 dark:bg-zinc-900 dark:text-green-300">
        <CheckCircle2 className="h-4 w-4" />
        {lastAction}
      </div>
    </div>
  )
}
