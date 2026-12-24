import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { api, ApiError } from '../lib/api'
import type {
  ConfirmResponse,
  DraftCard,
  DraftSessionResponse,
  DraftStatus,
} from '../lib/types'
import { useSpeech } from '../lib/useSpeech'
import { guardGrievance, guardReply } from '../lib/validate'
import { MicButton, ListeningBars } from './MicButton'
import { ChatBubble, TypingBubble } from './ChatBubble'
import { Composer } from './Composer'
import { TalukaDropdown } from './TalukaDropdown'
import { DraftReview } from './DraftCard'
import { ReceiptPanel } from './ReceiptPanel'
import { AlertIcon, SendIcon, ShieldIcon } from './icons'

interface Msg {
  id: string
  role: 'user' | 'agent'
  text: string
}

interface Session {
  draft_id: string
  stream_token: string
}

export function ReportView({ onCheckStatus }: { onCheckStatus: (id: string) => void }) {
  const { t, lang } = useI18n()

  const [messages, setMessages] = useState<Msg[]>([])
  const [session, setSession] = useState<Session | null>(null)
  const [card, setCard] = useState<DraftCard | null>(null)
  const [status, setStatus] = useState<DraftStatus | null>(null)
  const [missing, setMissing] = useState<string[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [cooldown, setCooldown] = useState(0)
  const [receipt, setReceipt] = useState<ConfirmResponse | null>(null)
  const [forceComposer, setForceComposer] = useState(false)
  const [privacyRequested, setPrivacyRequested] = useState(false)

  const threadRef = useRef<HTMLDivElement | null>(null)

  // Idle-screen voice input
  const [idleText, setIdleText] = useState('')
  const idleSpeech = useSpeech((final) =>
    setIdleText((p) => (p ? `${p} ${final}` : final).trim()),
  )

  const started = session !== null

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, loading, card, status])

  // 429 cooldown ticker
  useEffect(() => {
    if (cooldown <= 0) return
    const id = window.setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000)
    return () => window.clearInterval(id)
  }, [cooldown])

  const addMsg = (role: Msg['role'], text: string) =>
    setMessages((m) => [...m, { id: api.uuid(), role, text }])

  function handleError(err: unknown) {
    if (err instanceof ApiError) {
      if (err.isRateLimited) {
        setCooldown(err.retryAfterSeconds ?? 8)
        setError(t('rateLimited'))
        return
      }
      setError(err.message || t('errorGeneric'))
    } else {
      setError(t('errorGeneric'))
    }
  }

  function applyResponse(res: DraftSessionResponse, isStart: boolean) {
    if (isStart && res.stream_token) {
      setSession({ draft_id: res.draft_id, stream_token: res.stream_token })
    }
    setCard(res.draft_card)
    // Status + missing fields drive which control renders next, so the taluka
    // dropdown disappears automatically once the slot is filled.
    setStatus(res.status)
    setMissing(res.missing_required_fields || [])
    setForceComposer(false)
    for (const q of res.questions || []) addMsg('agent', q)
  }

  async function startFromText(text: string) {
    if (loading || cooldown > 0) return
    const guard = guardGrievance(text)
    if (!guard.ok) {
      setError(t('guardMessage'))
      return
    }
    setError(null)
    addMsg('user', text.trim())
    setIdleText('')
    setLoading(true)
    try {
      const res = await api.startSession({
        text: text.trim(),
        language_code: lang,
        privacy_requested: privacyRequested || undefined,
      })
      applyResponse(res, true)
    } catch (err) {
      handleError(err)
    } finally {
      setLoading(false)
    }
  }

  async function reply(text: string) {
    if (!session || loading || cooldown > 0) return
    if (!guardReply(text).ok) {
      setError(t('guardMessage'))
      return
    }
    setError(null)
    addMsg('user', text.trim())
    setLoading(true)
    try {
      const res = await api.replySession({
        draft_id: session.draft_id,
        stream_token: session.stream_token,
        text: text.trim(),
      })
      applyResponse(res, false)
    } catch (err) {
      handleError(err)
    } finally {
      setLoading(false)
    }
  }

  async function confirm() {
    if (!session || loading) return
    setError(null)
    setLoading(true)
    try {
      const res = await api.confirmSession({
        draft_id: session.draft_id,
        stream_token: session.stream_token,
      })
      setReceipt(res)
      setStatus('SUBMITTED')
    } catch (err) {
      handleError(err)
    } finally {
      setLoading(false)
    }
  }

  function resetAll() {
    setMessages([])
    setSession(null)
    setCard(null)
    setStatus(null)
    setMissing([])
    setReceipt(null)
    setError(null)
    setIdleText('')
    setPrivacyRequested(false)
    setForceComposer(false)
  }

  // ---- Submitted ----
  if (receipt) {
    return (
      <ReceiptPanel receipt={receipt} onStartNew={resetAll} onCheckStatus={onCheckStatus} />
    )
  }

  // ---- Idle (hero) ----
  if (!started) {
    const sendDisabled = loading || cooldown > 0
    return (
      <div className="flex flex-col items-center gap-6 py-6 text-center sm:py-10">
        <div className="space-y-2">
          <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
            {t('heroTitle')}
          </h1>
          <p className="mx-auto max-w-md text-sm text-slate-500 dark:text-slate-400">
            {t('heroSub')}
          </p>
        </div>

        <MicButton
          listening={idleSpeech.listening}
          disabled={!idleSpeech.supported || sendDisabled}
          onClick={() => idleSpeech.toggle(lang)}
        />
        <div className="h-5 text-sm font-medium" aria-live="polite">
          {idleSpeech.listening ? (
            <span className="inline-flex items-center gap-2 text-rose-600 dark:text-rose-400">
              <ListeningBars /> {t('listening')}
            </span>
          ) : idleSpeech.supported ? (
            <span className="text-slate-500 dark:text-slate-400">{t('tapToSpeak')}</span>
          ) : (
            <span className="text-amber-600 dark:text-amber-400">{t('noSpeech')}</span>
          )}
        </div>

        {idleSpeech.error === 'denied' && (
          <p className="text-xs text-rose-600 dark:text-rose-400">{t('micDenied')}</p>
        )}

        {/* Text box (fallback / secondary) */}
        <div className="w-full max-w-lg space-y-3">
          <div className="flex items-end gap-2">
            <textarea
              rows={2}
              value={idleText}
              onChange={(e) => {
                setIdleText(e.target.value)
                if (error) setError(null)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  startFromText(idleText)
                }
              }}
              placeholder={t('typePlaceholder')}
              aria-label={t('typePlaceholder')}
              className="input scroll-thin resize-none text-left"
            />
            <button
              type="button"
              onClick={() => startFromText(idleText)}
              disabled={sendDisabled || !idleText.trim()}
              className="btn-primary !px-3.5 !py-3"
              aria-label={t('send')}
            >
              <SendIcon width={18} height={18} />
            </button>
          </div>

          <label className="flex cursor-pointer items-center justify-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={privacyRequested}
              onChange={(e) => setPrivacyRequested(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            {t('privacyRequested')}
          </label>
        </div>

        {error && <ErrorBar text={error} cooldown={cooldown} />}

        <PrivacyNote />
      </div>
    )
  }

  // ---- Conversation ----
  const showTaluka =
    status === 'NEEDS_INFO' && missing.includes('broad_location_taluka')
  const showComposer =
    status === 'NEEDS_INFO' || (status === 'AWAITING_CONFIRM' && forceComposer)
  const showReview = status === 'AWAITING_CONFIRM' && !forceComposer

  return (
    <div className="flex flex-col gap-4">
      <div
        ref={threadRef}
        className="scroll-thin flex max-h-[52vh] min-h-[240px] flex-col gap-3 overflow-y-auto rounded-2xl bg-slate-100/60 p-4 dark:bg-slate-900/40 sm:max-h-[56vh]"
        aria-live="polite"
      >
        {messages.map((m) => (
          <ChatBubble key={m.id} role={m.role}>
            {m.text}
          </ChatBubble>
        ))}
        {loading && <TypingBubble />}
        {showTaluka && !loading && (
          <TalukaDropdown onSelect={(tk) => reply(tk)} disabled={loading || cooldown > 0} />
        )}
      </div>

      {error && <ErrorBar text={error} cooldown={cooldown} />}

      {showReview && card && (
        <DraftReview
          card={card}
          submitting={loading}
          onConfirm={confirm}
          onEdit={() => setForceComposer(true)}
        />
      )}

      {showComposer && (
        <Composer onSend={(text) => reply(text)} disabled={loading || cooldown > 0} />
      )}

      <div className="flex items-center justify-between gap-3">
        <PrivacyNote compact />
        <button
          type="button"
          onClick={resetAll}
          className="shrink-0 text-xs font-semibold text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
        >
          {t('newReport')}
        </button>
      </div>
    </div>
  )
}

function ErrorBar({ text, cooldown }: { text: string; cooldown: number }) {
  const { t } = useI18n()
  return (
    <div
      role="alert"
      className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-sm text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200"
    >
      <AlertIcon width={18} height={18} className="shrink-0" />
      <span>{text}</span>
      {cooldown > 0 && (
        <span className="ml-auto font-mono text-xs">
          {t('retryIn')} {cooldown}
          {t('seconds')}
        </span>
      )}
    </div>
  )
}

function PrivacyNote({ compact }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <div
      className={`flex items-start gap-2 text-slate-500 dark:text-slate-400 ${
        compact ? 'text-[11px]' : 'mx-auto max-w-md text-xs'
      }`}
    >
      <ShieldIcon
        width={compact ? 13 : 15}
        height={compact ? 13 : 15}
        className="mt-0.5 shrink-0 text-accent-600"
      />
      <span>{t('privacyNote')}</span>
    </div>
  )
}
