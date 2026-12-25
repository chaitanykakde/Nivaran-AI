import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { useSpeech } from '../lib/useSpeech'
import { MicButton, ListeningBars } from './MicButton'
import { SendIcon, SpinnerIcon } from './icons'

/** Joins already-typed text with freshly recognized speech. */
function joinSpeech(base: string, spoken: string): string {
  const b = base.trim()
  const s = spoken.trim()
  if (!b) return s
  if (!s) return b
  return `${b} ${s}`
}

/**
 * Reply composer: live voice-first chat. Words appear while speaking and the
 * turn is sent automatically when the citizen pauses.
 */
export function Composer({
  onSend,
  disabled,
  sending,
  placeholder,
}: {
  onSend: (text: string) => void
  disabled?: boolean
  sending?: boolean
  placeholder?: string
}) {
  const { t, setLang } = useI18n()
  const [text, setText] = useState('')
  const taRef = useRef<HTMLTextAreaElement | null>(null)
  const baseRef = useRef('')
  const sendRef = useRef(onSend)
  sendRef.current = onSend

  const { supported, listening, processing, level, error, toggle } = useSpeech({
    onInterim: (spoken, language) => {
      setLang(language)
      setText(joinSpeech(baseRef.current, spoken))
    },
    onFinal: (spoken, language) => {
      setLang(language)
      const next = joinSpeech(baseRef.current, spoken)
      setText(next)
      if (next.trim() && !disabled) {
        sendRef.current(next.trim())
        setText('')
        baseRef.current = ''
      }
    },
  })

  useEffect(() => {
    const el = taRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const onMic = () => {
    if (!listening) baseRef.current = text
    toggle()
  }

  const submit = () => {
    const v = text.trim()
    if (!v || disabled) return
    onSend(v)
    setText('')
    baseRef.current = ''
  }

  return (
    <div className="space-y-2">
      {(listening || processing) && (
        <div
          className="flex animate-popin items-center gap-2 rounded-xl bg-brand-50 px-3 py-2 text-sm font-medium text-brand-700 dark:bg-brand-950/40 dark:text-brand-300"
          aria-live="polite"
        >
          <ListeningBars level={level} />
          <span>{listening ? t('listening') : t('transcribing')}</span>
        </div>
      )}
      {error === 'denied' && (
        <p className="px-1 text-xs text-red-600 dark:text-red-400">{t('micDenied')}</p>
      )}
      {error === 'stt-failed' && (
        <p className="px-1 text-xs text-red-600 dark:text-red-400">{t('speechFailed')}</p>
      )}
      {error === 'empty' && (
        <p className="px-1 text-xs text-amber-700 dark:text-amber-400">{t('speechEmpty')}</p>
      )}
      <div className="flex items-end gap-2">
        {supported && (
          <MicButton
            size="sm"
            listening={listening}
            level={level}
            disabled={disabled || processing}
            onClick={onMic}
          />
        )}
        <div
          className={[
            'flex flex-1 items-end rounded-2xl border bg-white px-2 py-1.5 transition duration-200 dark:bg-slate-900',
            listening
              ? 'border-brand-500 shadow-glow ring-2 ring-brand-500/25'
              : 'border-slate-300 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-500/25 dark:border-slate-700',
          ].join(' ')}
        >
          <textarea
            ref={taRef}
            rows={1}
            value={text}
            disabled={disabled || processing}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit()
              }
            }}
            placeholder={placeholder || t('answerPlaceholder')}
            aria-label={placeholder || t('answerPlaceholder')}
            className="scroll-thin max-h-40 flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] text-slate-900 placeholder:text-slate-400 focus:outline-none dark:text-slate-100 dark:placeholder:text-slate-500"
          />
          <button
            type="button"
            onClick={submit}
            disabled={disabled || processing || !text.trim()}
            aria-label={t('send')}
            title={t('send')}
            className={[
              'mb-0.5 grid h-10 w-10 shrink-0 place-items-center rounded-xl text-white shadow-soft transition duration-200',
              text.trim()
                ? 'bg-brand-600 hover:bg-brand-700 hover:scale-105 active:scale-95'
                : 'bg-slate-300 dark:bg-slate-700',
              'disabled:cursor-not-allowed disabled:shadow-none',
            ].join(' ')}
          >
            {sending ? <SpinnerIcon width={18} height={18} /> : <SendIcon width={18} height={18} />}
          </button>
        </div>
      </div>
    </div>
  )
}
