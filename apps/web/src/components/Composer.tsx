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
 * Reply composer used inside the conversation: voice-first with a text
 * fallback. Recognized speech streams live into the editable box (interim +
 * final) so the user can review/tweak before sending.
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
  const { t, lang } = useI18n()
  const [text, setText] = useState('')
  const taRef = useRef<HTMLTextAreaElement | null>(null)
  // Text that existed in the box when the current dictation started.
  const baseRef = useRef('')

  const { supported, listening, error, toggle } = useSpeech({
    onInterim: (spoken) => setText(joinSpeech(baseRef.current, spoken)),
    onFinal: (spoken) => {
      setText(joinSpeech(baseRef.current, spoken))
      taRef.current?.focus()
    },
  })

  useEffect(() => {
    const el = taRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const onMic = () => {
    if (!listening) baseRef.current = text // preserve what was typed/dictated
    toggle(lang)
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
      {listening && (
        <div
          className="flex items-center gap-2 rounded-xl bg-brand-50 px-3 py-2 text-sm font-medium text-brand-700 dark:bg-brand-950/40 dark:text-brand-300"
          aria-live="polite"
        >
          <ListeningBars />
          <span>{t('listening')}</span>
        </div>
      )}
      {error === 'denied' && (
        <p className="px-1 text-xs text-red-600 dark:text-red-400">{t('micDenied')}</p>
      )}
      <div className="flex items-end gap-2">
        {supported && (
          <MicButton size="sm" listening={listening} disabled={disabled} onClick={onMic} />
        )}
        <div className="flex flex-1 items-end rounded-2xl border border-slate-300 bg-white px-2 py-1.5 transition focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-900">
          <textarea
            ref={taRef}
            rows={1}
            value={text}
            disabled={disabled}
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
            disabled={disabled || !text.trim()}
            aria-label={t('send')}
            title={t('send')}
            className="mb-0.5 grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-600 text-white shadow-soft transition hover:bg-brand-700 active:scale-95 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none dark:disabled:bg-slate-700"
          >
            {sending ? <SpinnerIcon width={18} height={18} /> : <SendIcon width={18} height={18} />}
          </button>
        </div>
      </div>
    </div>
  )
}
