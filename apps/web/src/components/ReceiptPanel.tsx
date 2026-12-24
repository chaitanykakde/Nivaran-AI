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
      <div className="flex flex-col items-center gap-2 bg-gradient-to-b from-accent-50 to-white px-6 py-7 text-center dark:from-accent-950/40 dark:to-slate-900">
        <span className="grid h-14 w-14 place-items-center rounded-full bg-accent-100 text-accent-600 dark:bg-accent-900/50 dark:text-accent-300">
          <CheckCircleIcon width={30} height={30} />
        </span>
        <h2 className="text-lg font-bold">{t('submittedTitle')}</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">{t('submittedSub')}</p>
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
