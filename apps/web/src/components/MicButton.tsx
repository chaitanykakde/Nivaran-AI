import { useI18n } from '../i18n/useI18n'
import { MicIcon, StopIcon } from './icons'

export function MicButton({
  listening,
  disabled,
  onClick,
  size = 'lg',
}: {
  listening: boolean
  disabled?: boolean
  onClick: () => void
  size?: 'lg' | 'sm'
}) {
  const { t } = useI18n()
  const dim = size === 'lg' ? 'h-24 w-24' : 'h-12 w-12'

  return (
    <div className="relative grid place-items-center">
      {listening && (
        <>
          <span
            className={`absolute ${dim} rounded-full bg-brand-500/25 animate-pulsering`}
            style={{ animationDelay: '0s' }}
            aria-hidden="true"
          />
          <span
            className={`absolute ${dim} rounded-full bg-brand-500/20 animate-pulsering`}
            style={{ animationDelay: '0.6s' }}
            aria-hidden="true"
          />
        </>
      )}
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        aria-pressed={listening}
        aria-label={listening ? t('tapToStop') : t('tapToSpeak')}
        className={[
          'relative z-10 grid place-items-center rounded-full text-white transition-all',
          dim,
          'focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-500/40 focus-visible:ring-offset-2 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-950',
          disabled
            ? 'cursor-not-allowed bg-slate-300 dark:bg-slate-700'
            : listening
              ? 'bg-brand-700 shadow-soft ring-4 ring-brand-500/30 active:scale-95'
              : 'bg-brand-600 shadow-soft hover:bg-brand-700 hover:scale-[1.03] active:scale-95',
        ].join(' ')}
      >
        {listening ? (
          <StopIcon width={size === 'lg' ? 28 : 18} height={size === 'lg' ? 28 : 18} />
        ) : (
          <MicIcon width={size === 'lg' ? 34 : 22} height={size === 'lg' ? 34 : 22} />
        )}
      </button>
    </div>
  )
}

/** Animated listening bars indicator (indigo accent). */
export function ListeningBars() {
  return (
    <div className="flex items-end gap-1" aria-hidden="true">
      {[0, 1, 2, 3, 4].map((i) => (
        <span
          key={i}
          className="w-1 rounded-full bg-brand-600 animate-bars dark:bg-brand-400"
          style={{ height: 16, animationDelay: `${i * 0.12}s` }}
        />
      ))}
    </div>
  )
}
