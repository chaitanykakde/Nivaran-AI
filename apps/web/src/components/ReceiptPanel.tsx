import { useI18n } from '../i18n/useI18n'
import type { ConfirmResponse } from '../lib/types'
import { formatDate } from '../lib/format'
import { CopyField } from './CopyField'
import { CheckCircleIcon } from './icons'

export function ReceiptPanel({
  receipt,
  onStartNew,
  onCheckStatus,
}: {
  receipt: ConfirmResponse
  onStartNew: () => void
  onCheckStatus: (id: string) => void
}) {
  const { t } = useI18n()
  return (
    <div className="animate-fadeup card overflow-hidden">
      <div className="flex flex-col items-center gap-2.5 bg-gradient-to-b from-brand-50 to-white px-6 py-8 text-center dark:from-brand-950/40 dark:to-slate-900">
        <span className="relative grid h-16 w-16 place-items-center">
          <span
            aria-hidden="true"
            className="absolute inset-0 rounded-full bg-brand-500/20 motion-safe:animate-pulsering"
          />
          <span className="animate-scalein grid h-16 w-16 place-items-center rounded-full bg-brand-600 text-white shadow-soft">
            <CheckCircleIcon width={32} height={32} strokeWidth={2.2} />
          </span>
        </span>
        <h2 className="text-xl font-extrabold tracking-tight">{t('submittedTitle')}</h2>
        <p className="max-w-xs text-sm leading-relaxed text-slate-500 dark:text-slate-400">
          {t('submittedSub')}
        </p>
      </div>

      <div className="space-y-4 px-6 py-5">
        <CopyField label={t('yourId')} value={receipt.grievance_id} />

        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/50 dark:bg-amber-950/30">
          <CopyField label={t('receipt')} value={receipt.receipt_token} />
          <p className="mt-2 text-xs leading-relaxed text-amber-700 dark:text-amber-300">
            {t('receiptNote')}
          </p>
        </div>

        <p className="text-xs text-slate-400">
          {t('submittedAt')}: {formatDate(receipt.submitted_at)}
        </p>

        <div className="flex flex-col gap-2 pt-1 sm:flex-row">
          <button
            type="button"
            className="btn-primary flex-1"
            onClick={() => onCheckStatus(receipt.grievance_id)}
          >
            {t('goToStatus')}
          </button>
          <button type="button" className="btn-outline sm:w-auto" onClick={onStartNew}>
            {t('startNew')}
          </button>
        </div>
      </div>
    </div>
  )
}
