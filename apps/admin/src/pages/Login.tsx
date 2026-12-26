import { useState } from 'react'
import { LogIn, Loader2, AlertCircle } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useI18n } from '../i18n'
import { DEMO_OFFICER, LOCAL_DEMO } from '../lib/config'
import { useReference } from '../lib/reference'

/** Hand mark reused from the console chrome. */
function HandMark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M8 13V5.5a1.5 1.5 0 0 1 3 0V11" />
      <path d="M11 11V4.5a1.5 1.5 0 0 1 3 0V11" />
      <path d="M14 11.5V6a1.5 1.5 0 0 1 3 0v6" />
      <path d="M17 8.5a1.5 1.5 0 0 1 3 0v4.5a7 7 0 0 1-7 7h-1.3a7 7 0 0 1-5.2-2.3L3 15.6a1.5 1.5 0 0 1 2.2-2l1.8 1.9" />
    </svg>
  )
}

export default function Login() {
  const { login, loginError } = useAuth()
  const { t } = useI18n()
  const { departments } = useReference()
  const [account, setAccount] = useState(LOCAL_DEMO ? DEMO_OFFICER.username : '')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const custom = account === 'custom'
  const demo = LOCAL_DEMO && !custom
  const loginName = custom ? username.trim() : account
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      await login(loginName, demo ? DEMO_OFFICER.password : password)
    } catch (err) {
      setError(err instanceof Error ? err.message : t.auth.failed)
    } finally {
      setSubmitting(false)
    }
  }

  const shownError = error ?? loginError

  return (
    <div className="relative flex min-h-full items-center justify-center overflow-hidden bg-zinc-50 p-4 dark:bg-zinc-950">
      {/* Soft brand aura behind the card. */}
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-[-10%] h-[420px] w-[420px] -translate-x-1/2 rounded-full bg-brand-500/10 blur-3xl dark:bg-brand-500/15"
      />
      <div className="relative w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm ring-1 ring-inset ring-white/15">
            <HandMark className="h-7 w-7" />
          </div>
          <h1 className="mt-4 text-xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            {t.app.name} · {t.app.console}
          </h1>
          <p className="mt-1 text-sm text-zinc-500">{t.auth.signInSubtitle}</p>
        </div>

        <form onSubmit={submit} className="card space-y-4 p-6">
          <div>
            <label htmlFor="login-account" className="mb-1 block text-xs font-medium text-zinc-500">Role or department</label>
            <select id="login-account" className="input w-full" value={account} required
              onChange={(event) => {
                setAccount(event.target.value)
                setPassword('')
                setError(null)
              }}>
              <option value="" disabled>Select an account</option>
              <option value="superadmin">Super Admin</option>
              <optgroup label="Department officers">
                {departments.map(({ department_id, department_name }) => (
                  <option key={department_id} value={`officer.${department_id.toLowerCase()}`}>
                    {department_name} · {department_id}
                  </option>
                ))}
              </optgroup>
              <option value="custom">Other officer account</option>
            </select>
          </div>
          {custom && (
            <div>
              <label htmlFor="login-username" className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.username}</label>
              <input id="login-username" value={username} onChange={(e) => setUsername(e.target.value)}
                autoComplete="username" className="input w-full" required />
            </div>
          )}
          {demo ? (
            <p className="text-xs text-zinc-500">Local demo accounts use synthetic grievance data.</p>
          ) : (
            <div>
              <label htmlFor="login-password" className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.password}</label>
              <input id="login-password" type="password" value={password}
                onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
                className="input w-full" required />
            </div>
          )}

          {shownError && (
            <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{shownError}</span>
            </div>
          )}

          <button type="submit" className="btn-primary w-full" disabled={submitting}>
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <LogIn className="h-4 w-4" />}
            {submitting ? t.auth.signingIn : t.auth.signIn}
          </button>

        </form>
      </div>
    </div>
  )
}
