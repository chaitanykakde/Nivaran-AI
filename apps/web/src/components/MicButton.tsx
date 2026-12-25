import { useI18n } from '../i18n/useI18n'
import { MicIcon, StopIcon } from './icons'

export function MicButton({
  listening,
  disabled,
  onClick,
  size = 'lg',
  level = 0,
}: {
  listening: boolean
  disabled?: boolean
  onClick: () => void
  size?: 'lg' | 'sm'
  level?: number
}) {
  const { t } = useI18n()
  const lg = size === 'lg'
  const dim = lg ? 'h-24 w-24' : 'h-12 w-12'
  const pulse = 1 + Math.min(0.18, level * 0.22)

  return (
    <div className="relative grid place-items-center">
      {listening && (
        <>
          <span
            className={`absolute ${dim} rounded-full bg-brand-500/25 motion-safe:animate-pulsering`}
            style={{ animationDelay: '0s', transform: `scale(${pulse})` }}
            aria-hidden="true"
          />
          <span
            className={`absolute ${dim} rounded-full bg-brand-500/20 motion-safe:animate-pulsering`}
            style={{ animationDelay: '0.65s' }}
            aria-hidden="true"
          />
          <span
            className={`absolute ${dim} rounded-full bg-brand-500/15 motion-safe:animate-pulsering`}
            style={{ animationDelay: '1.3s' }}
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
          'relative z-10 grid place-items-center rounded-full text-white transition-all duration-200 ease-out',
          dim,
          'focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-500/40 focus-visible:ring-offset-2 focus-visible:ring-offset-[#f3f5fb] dark:focus-visible:ring-offset-slate-950',
          disabled
            ? 'cursor-not-allowed bg-slate-300 dark:bg-slate-700'
            : listening
              ? 'bg-brand-700 shadow-glow ring-4 ring-brand-500/30 active:scale-95'
              : 'bg-brand-600 shadow-soft hover:bg-brand-700 hover:scale-[1.04] hover:shadow-glow active:scale-95',
        ].join(' ')}
      >
        {/* Inviting idle sheen on the large mic */}
        {lg && !listening && !disabled && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 rounded-full bg-gradient-to-b from-white/25 to-transparent"
          />
        )}
        {listening ? (
          <StopIcon width={lg ? 28 : 18} height={lg ? 28 : 18} />
        ) : (
          <MicIcon width={lg ? 34 : 22} height={lg ? 34 : 22} />
        )}
      </button>
    </div>
  )
}

/** Animated waveform-style bars indicator (indigo accent). */
export function ListeningBars({ level = 0 }: { level?: number }) {
  const heights = [10, 18, 14, 22, 12]
  return (
    <div className="flex h-5 items-center gap-[3px]" aria-hidden="true">
      {heights.map((h, i) => {
        const live = Math.max(0.28, Math.min(1, 0.35 + level * (0.7 + (i % 3) * 0.15)))
        return (
          <span
            key={i}
            className="w-[3px] origin-center rounded-full bg-brand-600 transition-transform duration-75 dark:bg-brand-400"
            style={{ height: h, transform: `scaleY(${level > 0.04 ? live : 0.35})` }}
          />
        )
      })}
    </div>
  )
}
