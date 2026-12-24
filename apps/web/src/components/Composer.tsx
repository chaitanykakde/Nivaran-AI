import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { useSpeech } from '../lib/useSpeech'
import { MicButton, ListeningBars } from './MicButton'
import { SendIcon } from './icons'

/**
 * Reply composer used inside the conversation: voice-first with a text
 * fallback. When speech recognizes a final transcript it fills the box so the
 * user can review/edit before sending.
 */
export function Composer({
  onSend,
  disabled,
  placeholder,
}: {
  onSend: (text: string) => void
  disabled?: boolean
  placeholder?: string
}) {
  const { t, lang } = useI18n()
  const [text, setText] = useState('')
  const taRef = useRef<HTMLTextAreaElement | null>(null)
  const { supported, listening, interim, error, toggle } = useSpeech((final) => {
    setText((prev) => (prev ? `${prev} ${final}` : final).trim())
    taRef.current?.focus()
  })

  useEffect(() => {
    const el = taRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const submit = () => {
    const v = text.trim()
    if (!v || disabled) return
    onSend(v)
    setText('')
  }

  return (
    <div className="space-y-1.5">
      {listening && (
        <div
          className="flex items-center gap-2 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300"
          aria-live="polite"
        >
          <ListeningBars />
          <span className="font-medium">{t('listening')}</span>
          <span className="truncate text-rose-500/80 dark:text-rose-400/80">
            {interim}
          </span>
        </div>
      )}
      {error === 'denied' && (
        <p className="px-1 text-xs text-rose-600 dark:text-rose-400">{t('micDenied')}</p>
      )}
      <div className="flex items-end gap-2">
        {supported && (
          <MicButton
            size="sm"
            listening={listening}
            disabled={disabled}
            onClick={() => toggle(lang)}
          />
        )}
        <div className="flex flex-1 items-end rounded-2xl border border-slate-300 bg-white px-2 py-1.5 focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-200 dark:border-slate-700 dark:bg-slate-900 dark:focus-within:ring-brand-900/60">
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
            className="scroll-thin max-h-40 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none dark:text-slate-100 dark:placeholder:text-slate-500"
          />
          <button
            type="button"
            onClick={submit}
            disabled={disabled || !text.trim()}
            aria-label={t('send')}
            className="btn-primary mb-0.5 !px-3 !py-2"
          >
            <SendIcon width={18} height={18} />
          </button>
        </div>
      </div>
    </div>
  )
}
