import { useState } from 'react'
import { LogIn, ShieldCheck, Loader2, AlertCircle } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useI18n } from '../i18n'
import { DEMO_OFFICER } from '../lib/config'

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
  const [username, setUsername] = useState(DEMO_OFFICER.username)
  const [password, setPassword] = useState(DEMO_OFFICER.password)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      await login(username.trim(), password)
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
            <label className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.username}</label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              className="input w-full"
              placeholder="officer.d002"
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.password}</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              className="input w-full"
              required
            />
          </div>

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

          <p className="flex items-center justify-center gap-1.5 text-center text-[11px] text-zinc-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            {t.auth.demoHint}
          </p>

          <div className="border-t border-zinc-200 pt-3 dark:border-zinc-800">
            <div className="mb-2 text-center text-[11px] font-medium text-zinc-400">
              Quick role switch (RBAC)
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              {[
                { label: 'Water · D002', user: 'officer.d002' },
                { label: 'Electrical · D005', user: 'officer.d005' },
                { label: 'Women Cell · D017', user: 'officer.d017' },
                { label: 'Super Admin', user: 'superadmin' },
              ].map((role) => (
                <button
                  key={role.user}
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setUsername(role.user)
                    setPassword(DEMO_OFFICER.password)
                  }}
                  className="rounded-lg border border-zinc-200 bg-zinc-50 px-2 py-1.5 text-[11px] font-medium text-zinc-600 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:border-brand-500/40 dark:hover:bg-brand-500/10"
                >
                  {role.label}
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
