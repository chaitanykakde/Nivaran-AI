// ---------------------------------------------------------------------------
// Display helpers — relative time, date/time formatting, SLA helpers.
// Operates on the live backend's ISO timestamps against the real clock.
// ---------------------------------------------------------------------------

export function timeAgo(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return '—'
  const diff = now.getTime() - new Date(iso).getTime()
  const abs = Math.abs(diff)
  const min = 60_000
  const hour = 60 * min
  const day = 24 * hour
  const suffix = diff < 0 ? ' from now' : ' ago'
  if (abs < min) return 'just now'
  if (abs < hour) return `${Math.round(abs / min)}m${suffix}`
  if (abs < day) return `${Math.round(abs / hour)}h${suffix}`
  const d = Math.round(abs / day)
  if (d < 30) return `${d}d${suffix}`
  return `${Math.round(d / 30)}mo${suffix}`
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** An open case is SLA-breached if its due time is in the past and it's not terminal. */
export function isSlaBreached(
  slaDueAt: string | null | undefined,
  status: string,
  now: Date = new Date(),
): boolean {
  if (!slaDueAt) return false
  if (status === 'RESOLVED' || status === 'CLOSED') return false
  return new Date(slaDueAt).getTime() < now.getTime()
}
