import clsx from 'clsx'
import { Lock, ShieldAlert, EyeOff, AlertTriangle, Clock, Activity } from 'lucide-react'
import type { GrievanceStatus, Priority } from '../lib/types'
import { useI18n } from '../i18n'
import { isSlaBreached, timeAgo } from '../lib/format'

// ===========================================================================
// ONE semantic tone system — traffic-light, used for every status / priority /
// health / SLA badge so the mapping is identical everywhere.
//   green  = done / healthy / OK
//   amber  = in-progress / pending / awaiting / human-queue
//   red    = disputed / breach / critical / degraded / error
//   slate  = new / submitted / informational (neutral)
//   brand  = the single indigo accent (non-status signals only)
//   violet = privacy marker (identity hidden)
// Each tone is a soft tint + readable fg + hairline ring + a leading dot, with
// good contrast in both light and dark.
// ===========================================================================

export type Tone = 'slate' | 'green' | 'amber' | 'red' | 'brand' | 'violet'

const TONE_CHIP: Record<Tone, string> = {
  slate:
    'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-300 dark:ring-zinc-500/25',
  green:
    'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/25',
  amber:
    'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/25',
  red: 'bg-red-50 text-red-700 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25',
  brand:
    'bg-brand-50 text-brand-700 ring-brand-200 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25',
  violet:
    'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:ring-violet-500/25',
}

const TONE_DOT: Record<Tone, string> = {
  slate: 'bg-zinc-400',
  green: 'bg-emerald-500',
  amber: 'bg-amber-500',
  red: 'bg-red-500',
  brand: 'bg-brand-500',
  violet: 'bg-violet-500',
}

/** Status → traffic-light tone (the single source of truth). */
export function statusTone(status: GrievanceStatus | string): Tone {
  switch (status) {
    case 'RESOLVED':
    case 'CLOSED':
      return 'green'
    case 'IN_REVIEW':
    case 'REOPENED':
      return 'amber'
    case 'DISPUTED':
      return 'red'
    case 'SUBMITTED':
    default:
      return 'slate'
  }
}

/** Priority → tone: calm neutral → amber → red (no rainbow). */
export function priorityTone(p: Priority): Tone {
  if (p === 'CRITICAL') return 'red'
  if (p === 'HIGH') return 'amber'
  return 'slate'
}

/** Free-text context-health value → tone. */
export function healthTone(h: string | null | undefined): Tone {
  if (!h) return 'slate'
  const v = h.toUpperCase()
  if (/\b(OK|HEALTHY|GOOD|FULL|FRESH|NOMINAL|GREEN)\b/.test(v)) return 'green'
  if (/\b(DEGRADED|STALE|ERROR|FAIL|FAILED|MISSING|CRITICAL|RED)\b/.test(v)) return 'red'
  if (/\b(PARTIAL|WARN|WARNING|DEGRADING|LOW|AMBER)\b/.test(v)) return 'amber'
  return 'slate'
}

export function StatusBadge({ status }: { status: GrievanceStatus | string }) {
  const { statusLabel } = useI18n()
  const known = (['SUBMITTED', 'IN_REVIEW', 'RESOLVED', 'DISPUTED', 'REOPENED', 'CLOSED'] as string[]).includes(
    status,
  )
  const tone = statusTone(status)
  const label = known ? statusLabel(status as GrievanceStatus) : prettify(status)
  return (
    <span className={clsx('chip', TONE_CHIP[tone])}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', TONE_DOT[tone])} />
      {label}
    </span>
  )
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { priorityLabel } = useI18n()
  const tone = priorityTone(priority)
  return (
    <span className={clsx('chip', TONE_CHIP[tone])}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', TONE_DOT[tone])} />
      {priorityLabel(priority)}
    </span>
  )
}

/** Context-health pill — green / amber / red by health state. */
export function ContextHealthBadge({ value }: { value: string | null | undefined }) {
  if (!value) return null
  const tone = healthTone(value)
  return (
    <span className={clsx('chip', TONE_CHIP[tone])}>
      <Activity className="h-3 w-3" />
      {prettify(value)}
    </span>
  )
}

// Human review uses the single brand accent (it is not a status).
export function HumanReviewBadge({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <span className={clsx('chip', TONE_CHIP.brand)}>
      <ShieldAlert className="h-3 w-3" />
      {compact ? '' : t.badges.humanReview}
    </span>
  )
}

// Sensitive lock — red as a quiet warning.
export function SensitiveBadge() {
  const { t } = useI18n()
  return (
    <span className={clsx('chip', TONE_CHIP.red)}>
      <Lock className="h-3 w-3" />
      {t.badges.sensitive}
    </span>
  )
}

// Identity hidden — violet privacy marker (distinct from status colors).
export function IdentityHiddenBadge() {
  const { t } = useI18n()
  return (
    <span className={clsx('chip', TONE_CHIP.violet)}>
      <EyeOff className="h-3 w-3" />
      {t.badges.identityHidden}
    </span>
  )
}

/** SLA chip — breach shows red; time remaining is neutral. */
export function SlaBadge({ slaDueAt, status }: { slaDueAt: string | null; status: string }) {
  const { t } = useI18n()
  if (!slaDueAt) return <span className="text-zinc-300 dark:text-zinc-600">—</span>
  const breached = isSlaBreached(slaDueAt, status)
  if (breached) {
    return (
      <span className={clsx('chip', TONE_CHIP.red)}>
        <AlertTriangle className="h-3 w-3" />
        {t.badges.slaBreached}
      </span>
    )
  }
  return (
    <span className={clsx('chip', TONE_CHIP.slate)}>
      <Clock className="h-3 w-3" />
      {timeAgo(slaDueAt)}
    </span>
  )
}

/** Generic neutral pill for arbitrary enum-ish values (lanes, reason codes, etc). */
export function Tag({ label, title }: { label: string; title?: string }) {
  return (
    <span className={clsx('chip', TONE_CHIP.slate)} title={title}>
      {prettify(label)}
    </span>
  )
}

export function prettify(s: string): string {
  return s
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}
