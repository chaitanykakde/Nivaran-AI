import { useI18n } from '../i18n/useI18n'
import { HandIcon } from './icons'

export type Role = 'user' | 'agent'

function AgentAvatar() {
  return (
    <div
      className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-100 text-brand-700 dark:bg-brand-950/60 dark:text-brand-300"
      aria-hidden="true"
    >
      <HandIcon width={17} height={17} strokeWidth={1.7} />
    </div>
  )
}

export function ChatBubble({
  role,
  children,
}: {
  role: Role
  children: React.ReactNode
}) {
  const { t } = useI18n()
  const isUser = role === 'user'
  return (
    <div className={`flex animate-fadeup gap-2.5 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      {isUser ? (
        <div
          className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-600 text-xs font-bold text-white"
          aria-hidden="true"
        >
          {t('you').slice(0, 2)}
        </div>
      ) : (
        <AgentAvatar />
      )}
      <div
        className={[
          'max-w-[80%] rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed',
          isUser
            ? 'rounded-tr-sm bg-brand-600 text-white'
            : 'rounded-tl-sm bg-white text-slate-800 shadow-card dark:bg-slate-800 dark:text-slate-100',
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
      <div className="flex items-center gap-1.5 rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-card dark:bg-slate-800">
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
