import { useI18n } from '../i18n/useI18n'
import { HandIcon, SpeakerIcon } from './icons'

export type Role = 'user' | 'agent'

function AgentAvatar({ speaking }: { speaking?: boolean }) {
  return (
    <div
      className={[
        'relative grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-100 text-brand-700 transition-shadow dark:bg-brand-950/60 dark:text-brand-300',
        speaking ? 'ring-2 ring-brand-400/70 ring-offset-1 ring-offset-white dark:ring-offset-slate-900' : '',
      ].join(' ')}
      aria-hidden="true"
    >
      <HandIcon width={17} height={17} strokeWidth={1.7} />
      {speaking && (
        <span className="absolute -bottom-1 -right-1 grid h-4 w-4 place-items-center rounded-full bg-brand-600 text-white shadow-sm animate-pulse">
          <SpeakerIcon width={9} height={9} strokeWidth={2.4} />
        </span>
      )}
    </div>
  )
}

export function ChatBubble({
  role,
  children,
  speaking,
}: {
  role: Role
  children: React.ReactNode
  speaking?: boolean
}) {
  const { t } = useI18n()
  const isUser = role === 'user'
  return (
    <div className={`flex animate-scalein gap-2.5 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      {isUser ? (
        <div
          className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white"
          aria-hidden="true"
        >
          {t('you').slice(0, 2)}
        </div>
      ) : (
        <AgentAvatar speaking={speaking} />
      )}
      <div
        className={[
          'max-w-[80%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed transition-shadow duration-200',
          isUser
            ? 'rounded-tr-md bg-brand-600 text-white shadow-soft'
            : speaking
              ? 'rounded-tl-md bg-white text-slate-800 shadow-card ring-1 ring-brand-300 dark:bg-slate-800 dark:text-slate-100 dark:ring-brand-700/70'
              : 'rounded-tl-md border border-slate-200/70 bg-white text-slate-800 shadow-card dark:border-slate-700/60 dark:bg-slate-800 dark:text-slate-100',
        ].join(' ')}
      >
        <span className="sr-only">{isUser ? t('you') : t('agent')}: </span>
        {children}
      </div>
    </div>
  )
}

export function TypingBubble() {
  const { t } = useI18n()
  return (
    <div className="flex animate-fadeup gap-2.5" aria-live="polite">
      <AgentAvatar />
      <div className="flex items-center gap-1.5 rounded-2xl rounded-tl-md border border-slate-200/70 bg-white px-4 py-3 shadow-card dark:border-slate-700/60 dark:bg-slate-800">
        <span className="sr-only">{t('thinking')}</span>
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="h-2 w-2 rounded-full bg-slate-400 animate-bouncedot dark:bg-slate-500"
            style={{ animationDelay: `${i * 0.18}s` }}
          />
        ))}
      </div>
    </div>
  )
}
