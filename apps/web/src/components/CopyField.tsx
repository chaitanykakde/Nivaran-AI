import { useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { CheckIcon, CopyIcon } from './icons'

export function CopyField({
  label,
  value,
  mono = true,
}: {
  label: string
  value: string
  mono?: boolean
}) {
  const { t } = useI18n()
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      /* clipboard may be blocked; value is still visible to copy manually */
    }
  }

  return (
    <div>
      <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </div>
      <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-1.5 pl-3 dark:border-slate-700 dark:bg-slate-800/60">
        <code
          className={`flex-1 select-all break-all text-sm text-slate-800 dark:text-slate-100 ${
            mono ? 'font-mono' : ''
          }`}
        >
          {value}
        </code>
        <button
          type="button"
          onClick={copy}
          className="btn-outline shrink-0 !px-2.5 !py-1.5 text-xs"
          aria-label={t('copy')}
        >
          {copied ? (
            <>
              <CheckIcon width={14} height={14} /> {t('copied')}
            </>
          ) : (
            <>
              <CopyIcon width={14} height={14} /> {t('copy')}
            </>
          )}
        </button>
      </div>
    </div>
  )
}
