import { useI18n } from '../i18n/useI18n'
import type { DraftCard as DraftCardT } from '../lib/types'
import { prettyEnum, privacyStyle, urgencyStyle } from '../lib/format'
import { CheckIcon, ShieldIcon } from './icons'

export function DraftReview({
  card,
  submitting,
  onConfirm,
  onEdit,
}: {
  card: DraftCardT
  submitting: boolean
  onConfirm: () => void
  onEdit: () => void
}) {
  const { t } = useI18n()

  const rows: { label: string; value: React.ReactNode }[] = [
    { label: t('category'), value: card.category_label || '—' },
    { label: t('department'), value: card.responsible_department_id || '—' },
    { label: t('taluka'), value: card.broad_location_taluka || '—' },
    ...(card.broad_location_locality
      ? [{ label: t('locality'), value: card.broad_location_locality }]
      : []),
    {
      label: t('urgency'),
      value: (
        <span className={`chip ${urgencyStyle(card.urgency)}`}>
          {prettyEnum(card.urgency)}
        </span>
      ),
    },
    {
      label: t('privacy'),
      value: (
        <span className={`chip ${privacyStyle(card.privacy_mode)}`}>
          <ShieldIcon width={12} height={12} />
          {prettyEnum(card.privacy_mode)}
        </span>
      ),
    },
  ]

  return (
    <div className="animate-scalein card overflow-hidden shadow-card-hover">
      <div className="flex items-center gap-3 border-b border-brand-800/30 bg-gradient-to-r from-brand-600 to-brand-700 px-5 py-4 text-white">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-white/15 ring-1 ring-inset ring-white/20">
          <CheckIcon width={18} height={18} strokeWidth={2.2} />
        </span>
        <div className="min-w-0">
          <div className="text-sm font-bold">{t('reviewTitle')}</div>
          <div className="text-xs text-brand-100">{t('reviewSub')}</div>
        </div>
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
        <div className="py-3">
          <dt className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
            {t('summary')}
          </dt>
          <dd className="text-sm leading-relaxed text-slate-700 dark:text-slate-200">
            {card.scrubbed_summary || '—'}
          </dd>
        </div>
      </dl>

      <div className="flex flex-col gap-2 border-t border-slate-100 px-5 py-4 dark:border-slate-800 sm:flex-row">
        <button
          type="button"
          className="btn-accent flex-1"
          disabled={submitting}
          onClick={onConfirm}
        >
          {submitting ? (
            t('submitting')
          ) : (
            <>
              <CheckIcon width={18} height={18} />
              {t('confirmSubmit')}
            </>
          )}
        </button>
        <button
          type="button"
          className="btn-outline sm:w-auto"
          disabled={submitting}
          onClick={onEdit}
        >
          {t('editInstead')}
        </button>
      </div>
    </div>
  )
}
