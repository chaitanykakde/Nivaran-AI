import { useI18n } from '../i18n/useI18n'

export type Role = 'user' | 'agent'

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
    <div
      className={`flex animate-fadeup gap-2.5 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
    >
      <div
        className={[
          'grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-bold',
          isUser
            ? 'bg-brand-600 text-white'
            : 'bg-accent-100 text-accent-700 dark:bg-accent-900/50 dark:text-accent-300',
        ].join(' ')}
        aria-hidden="true"
      >
        {isUser ? t('you').slice(0, 2) : 'AI'}
      </div>
      <div
        className={[
          'max-w-[80%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed',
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
      <div className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent-100 text-xs font-bold text-accent-700 dark:bg-accent-900/50 dark:text-accent-300">
        AI
      </div>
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
