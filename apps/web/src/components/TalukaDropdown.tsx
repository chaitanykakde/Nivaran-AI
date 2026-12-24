import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useI18n } from '../i18n/useI18n'
import { PinIcon } from './icons'

/**
 * Interactive slot-filling control. Rendered inline in the chat whenever the
 * agent reports `broad_location_taluka` as a missing required field. Selecting
 * a value submits it as a /reply text — the generalized pattern for turning a
 * missing slot into a friendly structured control.
 */
export function TalukaDropdown({
  onSelect,
  disabled,
}: {
  onSelect: (taluka: string) => void
  disabled?: boolean
}) {
  const { t } = useI18n()
  const [talukas, setTalukas] = useState<string[]>([])
  const [value, setValue] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    api
      .getTalukas()
      .then((list) => alive && setTalukas(list))
      .catch(() => alive && setTalukas([]))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [])

  return (
    <div className="animate-fadeup rounded-2xl border border-brand-200 bg-brand-50/60 p-3.5 dark:border-brand-900/60 dark:bg-brand-950/40">
      <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-brand-800 dark:text-brand-200">
        <PinIcon width={16} height={16} />
        {t('selectTaluka')}
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <select
          value={value}
          disabled={disabled || loading}
          onChange={(e) => setValue(e.target.value)}
          aria-label={t('selectTaluka')}
          className="input flex-1"
        >
          <option value="">{loading ? '…' : t('chooseTaluka')}</option>
          {talukas.map((tk) => (
            <option key={tk} value={tk}>
              {tk}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={disabled || !value}
          onClick={() => value && onSelect(value)}
          className="btn-primary sm:w-auto"
        >
          {t('send')}
        </button>
      </div>
    </div>
  )
}
