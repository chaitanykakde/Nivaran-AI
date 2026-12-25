import { useI18n } from '../i18n/useI18n'
import { CheckIcon } from './icons'

/**
 * Horizontal progress stepper for the report flow:
 *   0 → Describe · 1 → Clarify · 2 → Confirm
 * Shows clear complete / active / upcoming states and a connecting rail.
 * Purely presentational — driven by the caller's `current` index.
 */
export function Stepper({ current }: { current: 0 | 1 | 2 }) {
  const { t } = useI18n()
  const steps = [t('stepSpeak'), t('stepAnswer'), t('stepConfirm')]

  return (
    <ol
      className="mx-auto flex w-full max-w-sm items-center"
      aria-label={`${t('howTitle')} — ${current + 1}/3`}
    >
      {steps.map((label, i) => {
        const done = i < current
        const active = i === current
        return (
          <li
            key={label}
            className={i < steps.length - 1 ? 'flex flex-1 items-center' : 'flex items-center'}
          >
            <div className="flex flex-col items-center gap-1.5">
              <span
                aria-current={active ? 'step' : undefined}
                className={[
                  'grid h-8 w-8 place-items-center rounded-full text-xs font-bold transition-all duration-300',
                  done
                    ? 'bg-brand-600 text-white shadow-sm'
                    : active
                      ? 'bg-brand-600 text-white shadow-soft ring-4 ring-brand-500/20'
                      : 'bg-slate-100 text-slate-400 ring-1 ring-inset ring-slate-200 dark:bg-slate-800 dark:text-slate-500 dark:ring-slate-700',
                ].join(' ')}
              >
                {done ? <CheckIcon width={16} height={16} strokeWidth={2.4} /> : i + 1}
              </span>
              <span
                className={[
                  'text-[11px] font-semibold transition-colors',
                  active
                    ? 'text-brand-700 dark:text-brand-300'
                    : done
                      ? 'text-slate-600 dark:text-slate-300'
                      : 'text-slate-400 dark:text-slate-500',
                ].join(' ')}
              >
                {label}
              </span>
            </div>
            {i < steps.length - 1 && (
              <span className="mx-1.5 -mt-5 h-0.5 flex-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                <span
                  className="block h-full rounded-full bg-brand-600 transition-[width] duration-500 ease-out"
                  style={{ width: done ? '100%' : '0%' }}
                />
              </span>
            )}
          </li>
        )
      })}
    </ol>
  )
}
