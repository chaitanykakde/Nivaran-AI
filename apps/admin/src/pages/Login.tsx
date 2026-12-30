import { useState } from 'react'
import { DEPARTMENT_LEVELS } from '../lib/officerLabels'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { LogIn, Loader2, AlertCircle } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useI18n } from '../i18n'
import { demoPasswordFor } from '../lib/config'
import { useReference } from '../lib/reference'

/** Hand mark reused from the console chrome. */
function NivaranMark({ className }: { className?: string }) {
  return <img src="/nivaran-mark.png" alt="" className={className} />
}

export default function Login() {
  const { login, loginError, session } = useAuth()
  const { t } = useI18n()
  const { departments } = useReference()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const initialAccount = pathname.startsWith('/addressal/') ? 'resolver'
    : pathname.startsWith('/resolver/') ? (session?.role === 'OFFICER' ? session.username : '')
      : demoPasswordFor('officer.d002') ? 'officer.d002' : ''
  const [account, setAccount] = useState(initialAccount)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState(() => demoPasswordFor(initialAccount))
  const custom = account === 'custom'
  const loginName = custom ? username.trim() : account
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const next = await login(loginName, password)
      const matchingDesk = (next.role === 'RESOLVING_OFFICER' && pathname.startsWith('/addressal/'))
        || (next.role === 'OFFICER' && (pathname.startsWith('/resolver/') || pathname === '/grievances'))
      if (!matchingDesk) navigate(next.role === 'RESOLVING_OFFICER' ? '/addressal/queue'
        : next.role === 'OFFICER' ? '/resolver/work-orders' : '/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : t.auth.failed)
    } finally {
      setSubmitting(false)
    }
  }

  const shownError = error ?? loginError

  return (
    <main className="desk-signin grid min-h-screen bg-white md:grid-cols-2">
      <section className="flex items-center border-b border-[#dde3d8] bg-[#e5f0e8] px-6 py-10 text-[#182923] md:border-b-0 md:border-r md:px-16">
        <div className="mx-auto w-full max-w-lg">
          <NivaranMark className="h-14 w-14" />
          <p className="mt-6 text-sm font-semibold text-[#236354]">{t.app.org}</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight md:text-5xl">
            {t.app.name}
          </h1>
          <p className="mt-3 text-lg text-[#53665e]">{t.app.console}</p>
        </div>
      </section>
      <section className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-semibold text-[#182923]">{session ? 'Switch officer account' : t.auth.signIn}</h2>

          <p className="mb-6 mt-2 text-sm text-[#53665e]">{t.auth.signInSubtitle}</p>
          <form onSubmit={submit} className="desk-signin-form space-y-4 rounded-xl border border-[#dde3d8] p-6">
          <div>
            <label htmlFor="login-account" className="mb-1 block text-xs font-medium text-zinc-500">Role or department</label>
            <select id="login-account" className="input w-full" value={account} required
              onChange={(event) => {
                setAccount(event.target.value)
                setPassword(demoPasswordFor(event.target.value))
                setError(null)
              }}>
              <option value="" disabled>Select an account</option>
              <option value="superadmin">Super Admin</option>
              <option value="superadmin_readonly">Super Admin (view only)</option>
              <option value="resolver">Addressal Officer (Central Desk)</option>
              {DEPARTMENT_LEVELS.map(({level,label,prefix}) => <optgroup key={level} label={label}>
                {departments.map(({ department_id, department_name }) => (
                  <option key={`${level}-${department_id}`} value={`${prefix}.${department_id.toLowerCase()}`}>
                    {label} · {department_name} · {department_id}
                  </option>
                ))}
              </optgroup>)}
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
          <div>
              <label htmlFor="login-password" className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.password}</label>
              <input id="login-password" type="password" value={password}
                onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
                className="input w-full" required />
              {demoPasswordFor(account) && !custom && (
                <p className="mt-2 text-xs text-zinc-500">
                  Demo credentials are filled in for {account}.
                </p>
              )}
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

          </form>
          {session && <Link className="mt-4 inline-block text-sm text-[#236354] underline"
            to={session.role === 'RESOLVING_OFFICER' ? '/addressal/queue'
              : session.role === 'OFFICER' ? '/resolver/work-orders' : '/dashboard'}>Back to current workspace</Link>}
          <a href="/public/ai-logs" className="mt-5 inline-block text-sm font-medium text-[#236354] underline underline-offset-4">Public AI Transparency</a>
        </div>
      </section>
    </main>
  )
}
