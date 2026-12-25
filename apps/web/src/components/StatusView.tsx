import { useEffect, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { api, ApiError } from '../lib/api'
import type { FeedbackDecision, GrievancePublic } from '../lib/types'
import { formatDate, prettyEnum, statusStyle, urgencyStyle } from '../lib/format'
import { AlertIcon, CheckIcon, SearchIcon } from './icons'

export function StatusView({ prefillId }: { prefillId?: string | null }) {
  const { t } = useI18n()
  const [id, setId] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<GrievancePublic | null>(null)

  useEffect(() => {
    if (prefillId) {
      setId(prefillId)
      void lookup(prefillId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefillId])

  async function lookup(rawId: string) {
    const gid = rawId.trim()
    if (!gid || loading) return
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const res = await api.getGrievance(gid)
      setResult(res)
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setError(t('notFound'))
      else if (err instanceof ApiError && err.isRateLimited) setError(t('rateLimited'))
      else setError(err instanceof ApiError ? err.message : t('errorGeneric'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="space-y-1.5 text-center">
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{t('statusTitle')}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">{t('statusSub')}</p>
      </div>

      <div className="flex items-end gap-2">
        <div className="flex-1">
          <label htmlFor="grv-id" className="sr-only">
            {t('idPlaceholder')}
          </label>
          <input
            id="grv-id"
            value={id}
            onChange={(e) => setId(e.target.value.toUpperCase())}
            onKeyDown={(e) => e.key === 'Enter' && lookup(id)}
            placeholder={t('idPlaceholder')}
            className="input font-mono"
            autoComplete="off"
            spellCheck={false}
          />
        </div>
        <button
          type="button"
          onClick={() => lookup(id)}
          disabled={loading || !id.trim()}
          className="btn-primary !py-3"
        >
          <SearchIcon width={18} height={18} />
          <span className="hidden sm:inline">{loading ? t('looking') : t('lookUp')}</span>
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200"
        >
          <AlertIcon width={18} height={18} className="shrink-0" />
          {error}
        </div>
      )}

      {result && <StatusCard g={result} />}
    </div>
  )
}

function StatusCard({ g }: { g: GrievancePublic }) {
  const { t } = useI18n()
  const rows: { label: string; value: React.ReactNode }[] = [
    { label: t('category'), value: g.category_label || '—' },
    { label: t('department'), value: g.responsible_department_id || '—' },
    { label: t('taluka'), value: g.broad_location_taluka || '—' },
    {
      label: t('priority'),
      value: (
        <span className={`chip ${urgencyStyle(g.priority)}`}>{prettyEnum(g.priority)}</span>
      ),
    },
    { label: t('submittedAt'), value: formatDate(g.submitted_at) },
  ]

  return (
    <div className="animate-scalein card overflow-hidden">
      <div className="flex items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/60 px-5 py-4 dark:border-slate-800 dark:bg-slate-900/40">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            {t('yourId')}
          </div>
          <div className="font-mono text-sm font-bold tracking-tight">{g.grievance_id}</div>
        </div>
        <span className={`chip ${statusStyle(g.status)}`}>
          <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" aria-hidden="true" />
          {prettyEnum(g.status)}
        </span>
      </div>

      <dl className="divide-y divide-slate-100 px-5 dark:divide-slate-800">
        {rows.map((r) => (
          <div key={r.label} className="flex items-start justify-between gap-4 py-3">
            <dt className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              {r.label}
            </dt>
            <dd className="text-right text-sm font-medium text-slate-800 dark:text-slate-100">
              {r.value}
            </dd>
          </div>
        ))}
        {g.scrubbed_summary && (
          <div className="py-3">
            <dt className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
              {t('summary')}
            </dt>
            <dd className="text-sm leading-relaxed text-slate-700 dark:text-slate-200">
              {g.scrubbed_summary}
            </dd>
          </div>
        )}
      </dl>

      <FeedbackBox grievanceId={g.grievance_id} />
    </div>
  )
}

function FeedbackBox({ grievanceId }: { grievanceId: string }) {
  const { t } = useI18n()
  const [token, setToken] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState<FeedbackDecision | null>(null)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(decision: FeedbackDecision) {
    if (!token.trim() || busy) return
    setBusy(decision)
    setError(null)
    try {
      await api.sendFeedback({
        grievance_id: grievanceId,
        decision,
        receipt_token: token.trim(),
        note: note.trim() || undefined,
      })
      setDone(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errorGeneric'))
    } finally {
      setBusy(null)
    }
  }

  if (done) {
    return (
      <div className="flex items-center gap-2 border-t border-slate-100 px-5 py-4 text-sm font-medium text-green-700 dark:border-slate-800 dark:text-green-400">
        <CheckIcon width={18} height={18} />
        {t('feedbackSent')}
      </div>
    )
  }

  return (
    <div className="space-y-3 border-t border-slate-100 bg-slate-50/60 px-5 py-4 dark:border-slate-800 dark:bg-slate-900/40">
      <div>
        <div className="text-sm font-semibold">{t('feedbackTitle')}</div>
        <div className="text-xs text-slate-500 dark:text-slate-400">{t('feedbackNote')}</div>
      </div>
      <input
        value={token}
        onChange={(e) => setToken(e.target.value)}
        placeholder={t('receiptPlaceholder')}
        className="input font-mono"
        autoComplete="off"
        spellCheck={false}
      />
      <input
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder={t('noteOptional')}
        className="input"
      />
      {error && <p className="text-xs text-red-600 dark:text-red-400">{error}</p>}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => submit('CONFIRM')}
          disabled={!token.trim() || busy !== null}
          className="btn-accent flex-1"
        >
          {busy === 'CONFIRM' ? '…' : t('confirm')}
        </button>
        <button
          type="button"
          onClick={() => submit('DISPUTE')}
          disabled={!token.trim() || busy !== null}
          className="btn-outline flex-1"
        >
          {busy === 'DISPUTE' ? '…' : t('dispute')}
        </button>
      </div>
    </div>
  )
}
