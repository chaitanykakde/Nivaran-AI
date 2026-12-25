import { useEffect, useState } from 'react'
import { useI18n } from '../i18n/useI18n'
import { api, ApiError } from '../lib/api'
import { isAuthExpired, useAuth } from '../auth/AuthContext'
import type { CitizenGrievance } from '../lib/types'
import { formatDate, prettyEnum, statusStyle, urgencyStyle } from '../lib/format'
import {
  AlertIcon,
  CheckIcon,
  InboxIcon,
  LinkIcon,
  LogOutIcon,
  SpinnerIcon,
  UserIcon,
} from './icons'

// Mirror the backend's rules so we fail fast before the request.
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
function isValidEmail(email: string): boolean {
  return EMAIL_RE.test(email.trim())
}
function isStrongPassword(pw: string): boolean {
  return pw.length >= 8 && /[A-Za-z]/.test(pw) && /\d/.test(pw)
}

type AuthMode = 'signin' | 'signup' | 'forgot' | 'reset'

export function AccountView({
  resetToken,
  onCheckStatus,
}: {
  resetToken?: string | null
  onCheckStatus: (id: string) => void
}) {
  const { ready, isAuthenticated } = useAuth()
  const [mode, setMode] = useState<AuthMode>(resetToken ? 'reset' : 'signin')

  // A reset token arriving via ?token= jumps straight to the reset screen.
  useEffect(() => {
    if (resetToken) setMode('reset')
  }, [resetToken])

  if (!ready) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
        <SpinnerIcon width={24} height={24} />
      </div>
    )
  }

  if (isAuthenticated) {
    return <Dashboard onCheckStatus={onCheckStatus} />
  }

  return (
    <div className="mx-auto w-full max-w-md animate-fadeup">
      {mode === 'signin' && <SignIn onMode={setMode} />}
      {mode === 'signup' && <SignUp onMode={setMode} />}
      {mode === 'forgot' && <Forgot onMode={setMode} />}
      {mode === 'reset' && <ResetPassword presetToken={resetToken} onMode={setMode} />}
    </div>
  )
}

// --- shared bits ----------------------------------------------------------

function FormHeader({ title, sub }: { title: string; sub: string }) {
  return (
    <div className="mb-5 space-y-1.5 text-center">
      <span className="mx-auto mb-2 grid h-12 w-12 place-items-center rounded-2xl bg-brand-50 text-brand-700 ring-1 ring-inset ring-brand-100 dark:bg-brand-950/60 dark:text-brand-300 dark:ring-brand-900/60">
        <UserIcon width={22} height={22} />
      </span>
      <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
      <p className="text-sm text-slate-500 dark:text-slate-400">{sub}</p>
    </div>
  )
}

function Field({
  id,
  label,
  type,
  value,
  onChange,
  placeholder,
  autoComplete,
}: {
  id: string
  label: string
  type: string
  value: string
  onChange: (v: string) => void
  placeholder?: string
  autoComplete?: string
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-xs font-semibold text-slate-600 dark:text-slate-300">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoComplete={autoComplete}
        className="input"
        spellCheck={false}
      />
    </div>
  )
}

function ErrorNote({ text }: { text: string }) {
  return (
    <div
      role="alert"
      className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300"
    >
      <AlertIcon width={18} height={18} className="shrink-0" />
      <span>{text}</span>
    </div>
  )
}

function SuccessNote({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 rounded-xl border border-green-200 bg-green-50 px-3.5 py-2.5 text-sm text-green-700 dark:border-green-900/50 dark:bg-green-950/30 dark:text-green-300">
      <CheckIcon width={18} height={18} className="shrink-0" />
      <span>{text}</span>
    </div>
  )
}

function LinkButton({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="font-semibold text-brand-700 hover:underline dark:text-brand-300"
    >
      {children}
    </button>
  )
}

// --- Sign in --------------------------------------------------------------

function SignIn({ onMode }: { onMode: (m: AuthMode) => void }) {
  const { t } = useI18n()
  const { login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!isValidEmail(email)) return setError(t('invalidEmail'))
    if (!password) return setError(t('invalidCredentials'))
    setError(null)
    setBusy(true)
    try {
      await login(email, password)
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setError(t('invalidCredentials'))
      else if (err instanceof ApiError && err.isRateLimited) setError(t('rateLimited'))
      else setError(err instanceof ApiError ? err.message : t('errorGeneric'))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-4 p-6 sm:p-7">
      <FormHeader title={t('authSignInTitle')} sub={t('authSignInSub')} />
      <Field id="si-email" label={t('emailLabel')} type="email" value={email} onChange={setEmail} placeholder={t('emailPlaceholder')} autoComplete="email" />
      <Field id="si-pw" label={t('passwordLabel')} type="password" value={password} onChange={setPassword} autoComplete="current-password" />
      {error && <ErrorNote text={error} />}
      <button type="submit" disabled={busy} className="btn-primary w-full">
        {busy ? t('signingIn') : t('signInCta')}
      </button>
      <div className="flex items-center justify-between text-sm">
        <LinkButton onClick={() => onMode('forgot')}>{t('forgotPassword')}</LinkButton>
        <span className="text-slate-500 dark:text-slate-400">
          {t('noAccountPrompt')}{' '}
          <LinkButton onClick={() => onMode('signup')}>{t('createAccountLink')}</LinkButton>
        </span>
      </div>
    </form>
  )
}

// --- Sign up --------------------------------------------------------------

function SignUp({ onMode }: { onMode: (m: AuthMode) => void }) {
  const { t } = useI18n()
  const { signup } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!isValidEmail(email)) return setError(t('invalidEmail'))
    if (!isStrongPassword(password)) return setError(t('weakPassword'))
    if (password !== confirm) return setError(t('passwordMismatch'))
    setError(null)
    setBusy(true)
    try {
      await signup(email, password)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setError(t('emailExists'))
      else if (err instanceof ApiError && err.status === 422) setError(t('weakPassword'))
      else if (err instanceof ApiError && err.isRateLimited) setError(t('rateLimited'))
      else setError(err instanceof ApiError ? err.message : t('errorGeneric'))
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-4 p-6 sm:p-7">
      <FormHeader title={t('authSignUpTitle')} sub={t('authSignUpSub')} />
      <Field id="su-email" label={t('emailLabel')} type="email" value={email} onChange={setEmail} placeholder={t('emailPlaceholder')} autoComplete="email" />
      <Field id="su-pw" label={t('passwordLabel')} type="password" value={password} onChange={setPassword} placeholder={t('passwordPlaceholder')} autoComplete="new-password" />
      <Field id="su-pw2" label={t('confirmPasswordLabel')} type="password" value={confirm} onChange={setConfirm} autoComplete="new-password" />
      {error && <ErrorNote text={error} />}
      <button type="submit" disabled={busy} className="btn-primary w-full">
        {busy ? t('creatingAccount') : t('signUpCta')}
      </button>
      <div className="text-center text-sm text-slate-500 dark:text-slate-400">
        {t('haveAccountPrompt')}{' '}
        <LinkButton onClick={() => onMode('signin')}>{t('signInLink')}</LinkButton>
      </div>
    </form>
  )
}

// --- Forgot password ------------------------------------------------------

function Forgot({ onMode }: { onMode: (m: AuthMode) => void }) {
  const { t } = useI18n()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!isValidEmail(email)) return setError(t('invalidEmail'))
    setError(null)
    setBusy(true)
    try {
      await api.requestPasswordReset(email.trim().toLowerCase())
      setSent(true)
    } catch (err) {
      if (err instanceof ApiError && err.isRateLimited) setError(t('rateLimited'))
      else setError(err instanceof ApiError ? err.message : t('errorGeneric'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-4 p-6 sm:p-7">
      <FormHeader title={t('forgotTitle')} sub={t('forgotSub')} />
      {sent ? (
        <>
          <SuccessNote text={t('resetSentMsg')} />
          <div className="flex flex-col gap-2">
            <button type="button" onClick={() => onMode('reset')} className="btn-primary w-full">
              {t('resetTitle')}
            </button>
            <button type="button" onClick={() => onMode('signin')} className="btn-ghost w-full">
              {t('backToSignIn')}
            </button>
          </div>
        </>
      ) : (
        <>
          <Field id="fp-email" label={t('emailLabel')} type="email" value={email} onChange={setEmail} placeholder={t('emailPlaceholder')} autoComplete="email" />
          {error && <ErrorNote text={error} />}
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? t('sending') : t('sendResetLink')}
          </button>
          <div className="text-center text-sm">
            <LinkButton onClick={() => onMode('signin')}>{t('backToSignIn')}</LinkButton>
          </div>
        </>
      )}
    </form>
  )
}

// --- Reset password -------------------------------------------------------

function ResetPassword({
  presetToken,
  onMode,
}: {
  presetToken?: string | null
  onMode: (m: AuthMode) => void
}) {
  const { t } = useI18n()
  const [token, setToken] = useState(presetToken || '')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (presetToken) setToken(presetToken)
  }, [presetToken])

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy) return
    if (!token.trim()) return setError(t('invalidResetToken'))
    if (!isStrongPassword(password)) return setError(t('weakPassword'))
    if (password !== confirm) return setError(t('passwordMismatch'))
    setError(null)
    setBusy(true)
    try {
      await api.confirmPasswordReset(token.trim(), password)
      setDone(true)
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) setError(t('invalidResetToken'))
      else if (err instanceof ApiError && err.status === 422) setError(t('weakPassword'))
      else if (err instanceof ApiError && err.isRateLimited) setError(t('rateLimited'))
      else setError(err instanceof ApiError ? err.message : t('errorGeneric'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-4 p-6 sm:p-7">
      <FormHeader title={t('resetTitle')} sub={t('resetSub')} />
      {done ? (
        <>
          <SuccessNote text={t('resetDone')} />
          <button type="button" onClick={() => onMode('signin')} className="btn-primary w-full">
            {t('signInCta')}
          </button>
        </>
      ) : (
        <>
          <Field id="rp-token" label={t('resetTokenLabel')} type="text" value={token} onChange={setToken} placeholder={t('resetTokenPlaceholder')} />
          <Field id="rp-pw" label={t('newPasswordLabel')} type="password" value={password} onChange={setPassword} placeholder={t('passwordPlaceholder')} autoComplete="new-password" />
          <Field id="rp-pw2" label={t('confirmPasswordLabel')} type="password" value={confirm} onChange={setConfirm} autoComplete="new-password" />
          {error && <ErrorNote text={error} />}
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? t('updatingPassword') : t('updatePasswordCta')}
          </button>
          <div className="text-center text-sm">
            <LinkButton onClick={() => onMode('signin')}>{t('backToSignIn')}</LinkButton>
          </div>
        </>
      )}
    </form>
  )
}

// --- Dashboard (authenticated) -------------------------------------------

function Dashboard({ onCheckStatus }: { onCheckStatus: (id: string) => void }) {
  const { t } = useI18n()
  const { user, logout, clearSession } = useAuth()
  const [items, setItems] = useState<CitizenGrievance[] | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  async function load() {
    setLoading(true)
    setError(null)
    try {
      setItems(await api.myGrievances())
    } catch (err) {
      if (isAuthExpired(err)) {
        setError(t('sessionExpired'))
        clearSession()
        return
      }
      setError(err instanceof ApiError ? err.message : t('errorGeneric'))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="mx-auto w-full max-w-2xl animate-fadeup space-y-5">
      {/* Profile card */}
      <div className="card flex items-center gap-4 p-5">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-brand-600 text-white shadow-soft">
          <UserIcon width={24} height={24} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            {t('memberEmail')}
          </div>
          <div className="truncate text-sm font-bold text-slate-900 dark:text-white">
            {user?.email}
          </div>
          <span
            className={`chip mt-1 ${
              user?.is_verified
                ? 'bg-green-50 text-green-700 dark:bg-green-500/10 dark:text-green-400'
                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
            }`}
          >
            {user?.is_verified ? t('verifiedBadge') : t('unverifiedBadge')}
          </span>
        </div>
        <button type="button" onClick={() => void logout()} className="btn-outline shrink-0 gap-2">
          <LogOutIcon width={16} height={16} />
          <span className="hidden sm:inline">{t('signOut')}</span>
        </button>
      </div>

      {/* My grievances */}
      <div className="card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-100 bg-slate-50/60 px-5 py-4 dark:border-slate-800 dark:bg-slate-900/40">
          <InboxIcon width={18} height={18} className="text-brand-600 dark:text-brand-300" />
          <h2 className="text-sm font-bold">{t('myGrievancesTitle')}</h2>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 px-5 py-10 text-sm text-slate-400">
            <SpinnerIcon width={18} height={18} /> {t('loadingGrievances')}
          </div>
        ) : error ? (
          <div className="px-5 py-5">
            <ErrorNote text={error} />
          </div>
        ) : items && items.length > 0 ? (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {items.map((g) => (
              <li key={g.grievance_id}>
                <button
                  type="button"
                  onClick={() => onCheckStatus(g.grievance_id)}
                  className="flex w-full items-start justify-between gap-3 px-5 py-4 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/40"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-sm font-bold tracking-tight">{g.grievance_id}</div>
                    <div className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
                      {g.category_label || g.category_id || '—'} · {formatDate(g.submitted_at)}
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <span className={`chip ${statusStyle(g.status)}`}>
                      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" aria-hidden="true" />
                      {prettyEnum(g.status)}
                    </span>
                    {g.priority && (
                      <span className={`chip ${urgencyStyle(g.priority)}`}>{prettyEnum(g.priority)}</span>
                    )}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-5 py-8 text-center text-sm text-slate-500 dark:text-slate-400">
            {t('noGrievances')}
          </p>
        )}
      </div>

      {/* Claim an anonymous ticket */}
      <ClaimBox onClaimed={() => void load()} />
    </div>
  )
}

function ClaimBox({ onClaimed }: { onClaimed: () => void }) {
  const { t } = useI18n()
  const { clearSession } = useAuth()
  const [gid, setGid] = useState('')
  const [receipt, setReceipt] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (busy || !gid.trim() || !receipt.trim()) return
    setError(null)
    setBusy(true)
    try {
      await api.claimGrievance(gid.trim(), receipt.trim())
      setDone(true)
      setGid('')
      setReceipt('')
      onClaimed()
    } catch (err) {
      if (isAuthExpired(err)) {
        // 403 here means the receipt code was wrong, not the session — only a
        // 401 clears the session.
        if (err instanceof ApiError && err.status === 401) {
          setError(t('sessionExpired'))
          clearSession()
        } else {
          setError(err instanceof ApiError ? err.message : t('errorGeneric'))
        }
      } else {
        setError(err instanceof ApiError ? err.message : t('errorGeneric'))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-3 p-5">
      <div className="flex items-center gap-2">
        <LinkIcon width={18} height={18} className="text-brand-600 dark:text-brand-300" />
        <div>
          <h2 className="text-sm font-bold">{t('claimTitle')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">{t('claimSub')}</p>
        </div>
      </div>
      <input
        value={gid}
        onChange={(e) => setGid(e.target.value.toUpperCase())}
        placeholder={t('claimGrievanceIdPlaceholder')}
        className="input font-mono"
        autoComplete="off"
        spellCheck={false}
      />
      <input
        value={receipt}
        onChange={(e) => setReceipt(e.target.value)}
        placeholder={t('claimReceiptPlaceholder')}
        className="input font-mono"
        autoComplete="off"
        spellCheck={false}
      />
      {error && <ErrorNote text={error} />}
      {done && <SuccessNote text={t('claimDone')} />}
      <button type="submit" disabled={busy || !gid.trim() || !receipt.trim()} className="btn-primary w-full">
        {busy ? t('claiming') : t('claimCta')}
      </button>
    </form>
  )
}
