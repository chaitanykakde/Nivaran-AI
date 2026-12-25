import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { useTts } from '../lib/useTts'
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
import { LocationPanel } from './TalukaDropdown'
import { DraftReview } from './DraftCard'
import { ReceiptPanel } from './ReceiptPanel'
import { AlertIcon, SearchIcon, SendIcon, ShieldIcon, SpinnerIcon } from './icons'

interface Msg {
  id: string
  role: 'user' | 'agent'
  text: string
}

interface Session {
  draft_id: string
  stream_token: string
}

/** Joins already-typed text with freshly recognized speech. */
function joinSpeech(base: string, spoken: string): string {
  const b = base.trim()
  const s = spoken.trim()
  if (!b) return s
  if (!s) return b
  return `${b} ${s}`
}

export function ReportView({ onCheckStatus }: { onCheckStatus: (id: string) => void }) {
  const { t, lang } = useI18n()
  const tts = useTts()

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
  const spokenRef = useRef<Set<string>>(new Set())
  const [speakingIds, setSpeakingIds] = useState<string[]>([])

  // Idle-screen voice input — streams live into the editable box.
  const [idleText, setIdleText] = useState('')
  const idleBaseRef = useRef('')
  const idleSpeech = useSpeech({
    onInterim: (spoken) => setIdleText(joinSpeech(idleBaseRef.current, spoken)),
    onFinal: (spoken) => setIdleText(joinSpeech(idleBaseRef.current, spoken)),
  })
  const onIdleMic = () => {
    if (!idleSpeech.listening) idleBaseRef.current = idleText
    if (error) setError(null)
    idleSpeech.toggle(lang)
  }

  const started = session !== null

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, loading, card, status])

  // Read the newest agent turn aloud (if read-aloud is on). The agent often
  // asks several questions at once — each is a separate bubble — so we speak the
  // whole trailing run of just-added agent messages as ONE ordered utterance.
  useEffect(() => {
    const last = messages[messages.length - 1]
    if (!last || last.role !== 'agent') return
    const group: Msg[] = []
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i]
      if (m.role === 'agent' && !spokenRef.current.has(m.id)) group.unshift(m)
      else break
    }
    if (group.length === 0) return
    group.forEach((g) => spokenRef.current.add(g.id))
    setSpeakingIds(group.map((g) => g.id))
    tts.speak(group.map((g) => g.text).join('. '))
  }, [messages, tts])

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
    // Status + missing fields drive which control renders next, so the location
    // panel disappears automatically once the slot is filled.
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
    idleBaseRef.current = ''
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
    tts.cancel()
    spokenRef.current = new Set()
    setSpeakingIds([])
    setMessages([])
    setSession(null)
    setCard(null)
    setStatus(null)
    setMissing([])
    setReceipt(null)
    setError(null)
    setIdleText('')
    idleBaseRef.current = ''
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
      <div className="flex animate-fadeup flex-col items-center gap-6 py-4 text-center sm:py-8">
        <div className="flex flex-wrap items-center justify-center gap-2">
          {[t('stepSpeak'), t('stepAnswer'), t('stepConfirm')].map((label, i) => (
            <span
              key={label}
              className={[
                'chip',
                i === 0
                  ? 'bg-brand-600 text-white'
                  : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
              ].join(' ')}
            >
              {i + 1}. {label}
            </span>
          ))}
        </div>

        <div className="space-y-2">
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 sm:text-4xl dark:text-white">
            {t('heroTitle')}
          </h1>
          <p className="mx-auto max-w-lg text-[15px] leading-relaxed text-slate-500 dark:text-slate-400">
            {t('heroSub')}
          </p>
        </div>

        <MicButton
          listening={idleSpeech.listening}
          disabled={!idleSpeech.supported || sendDisabled}
          onClick={onIdleMic}
        />
        <div className="-mt-1 h-6 text-sm font-semibold" aria-live="polite">
          {idleSpeech.listening ? (
            <span className="inline-flex items-center gap-2 text-brand-700 dark:text-brand-300">
              <ListeningBars /> {t('listening')}
            </span>
          ) : idleSpeech.supported ? (
            <span className="text-slate-600 dark:text-slate-300">{t('tapToSpeak')}</span>
          ) : (
            <span className="text-amber-700 dark:text-amber-400">{t('noSpeech')}</span>
          )}
        </div>

        {idleSpeech.error === 'denied' && (
          <p className="-mt-3 text-xs text-red-600 dark:text-red-400">{t('micDenied')}</p>
        )}

        {/* Text box (secondary input) */}
        <div className="w-full max-w-xl space-y-3">
          {idleSpeech.supported && (
            <div className="flex items-center gap-3 text-xs font-medium uppercase tracking-wide text-slate-400">
              <span className="h-px flex-1 bg-slate-200 dark:bg-slate-800" />
              {t('orType')}
              <span className="h-px flex-1 bg-slate-200 dark:bg-slate-800" />
            </div>
          )}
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
              className="input scroll-thin resize-none text-left text-[15px]"
            />
            <button
              type="button"
              onClick={() => startFromText(idleText)}
              disabled={sendDisabled || !idleText.trim()}
              className="grid h-[52px] w-[52px] shrink-0 place-items-center rounded-xl bg-brand-600 text-white shadow-soft transition hover:bg-brand-700 active:scale-95 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none dark:disabled:bg-slate-700"
              aria-label={t('send')}
              title={t('send')}
            >
              {loading ? <SpinnerIcon width={20} height={20} /> : <SendIcon width={20} height={20} />}
            </button>
          </div>

          <label className="flex cursor-pointer items-center justify-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
            <input
              type="checkbox"
              checked={privacyRequested}
              onChange={(e) => setPrivacyRequested(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500 dark:border-slate-600 dark:bg-slate-800"
            />
            {t('privacyRequested')}
          </label>
        </div>

        {error && <ErrorBar text={error} cooldown={cooldown} />}

        {/* Secondary CTA — track an existing report */}
        <button
          type="button"
          onClick={() => onCheckStatus('')}
          className="btn-outline mt-1 gap-2 text-sm"
        >
          <SearchIcon width={16} height={16} />
          <span className="text-slate-500 dark:text-slate-400">{t('trackHint')}</span>
          <span className="font-semibold text-brand-700 dark:text-brand-300">{t('trackCta')}</span>
        </button>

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
    <div className="flex animate-fadeup flex-col gap-4">
      <div
        ref={threadRef}
        className="scroll-thin flex max-h-[52vh] min-h-[240px] flex-col gap-3 overflow-y-auto rounded-2xl bg-slate-50 p-4 dark:bg-slate-950/40 sm:max-h-[56vh]"
        aria-live="polite"
      >
        {messages.map((m) => (
          <ChatBubble
            key={m.id}
            role={m.role}
            speaking={tts.speaking && speakingIds.includes(m.id)}
          >
            {m.text}
          </ChatBubble>
        ))}
        {loading && <TypingBubble />}
        {showTaluka && !loading && (
          <LocationPanel onSubmit={(loc) => reply(loc)} disabled={loading || cooldown > 0} />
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
        <Composer
          onSend={(text) => reply(text)}
          disabled={loading || cooldown > 0}
          sending={loading}
        />
      )}

      <div className="flex items-center justify-between gap-3">
        <PrivacyNote compact />
        <button
          type="button"
          onClick={resetAll}
          className="shrink-0 text-xs font-semibold text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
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
      className={`flex items-center gap-1.5 text-slate-400 dark:text-slate-500 ${
        compact ? 'text-[11px]' : 'mx-auto max-w-md text-xs'
      }`}
    >
      <ShieldIcon
        width={compact ? 13 : 14}
        height={compact ? 13 : 14}
        className="shrink-0"
      />
      <span>{t('privacyNote')}</span>
    </div>
  )
}
