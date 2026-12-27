import { useState } from 'react'
import { LogIn, Loader2, AlertCircle } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useI18n } from '../i18n'
import { DEMO_PASSWORD } from '../lib/config'
import { useReference } from '../lib/reference'

/** Hand mark reused from the console chrome. */
function NivaranMark({ className }: { className?: string }) {
  return <img src="/nivaran-mark.png" alt="" className={className} />
}

export default function Login() {
  const { login, loginError } = useAuth()
  const { t } = useI18n()
  const { departments } = useReference()
  const [account, setAccount] = useState(DEMO_PASSWORD ? 'superadmin' : '')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState(DEMO_PASSWORD)
  const custom = account === 'custom'
  const loginName = custom ? username.trim() : account
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      await login(loginName, password)
    } catch (err) {
      setError(err instanceof Error ? err.message : t.auth.failed)
    } finally {
      setSubmitting(false)
    }
  }

  const shownError = error ?? loginError

  return (
    <main className="desk-signin grid min-h-screen bg-white md:grid-cols-2">
      <section className="flex items-center border-b border-[#e1e5ed] bg-[#f1f3f8] px-6 py-10 text-[#192438] md:border-b-0 md:border-r md:px-16">
        <div className="mx-auto w-full max-w-lg">
          <NivaranMark className="h-14 w-14" />
          <p className="mt-6 text-sm font-semibold text-[#3d489f]">{t.app.org}</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight md:text-5xl">
            {t.app.name}
          </h1>
          <p className="mt-3 text-lg text-[#46546b]">{t.app.console}</p>
        </div>
      </section>
      <section className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <h2 className="text-2xl font-semibold text-[#192438]">{t.auth.signIn}</h2>

          <p className="mb-6 mt-2 text-sm text-[#46546b]">{t.auth.signInSubtitle}</p>
          <form onSubmit={submit} className="desk-signin-form space-y-4 rounded-xl border border-[#e1e5ed] p-6">
          <div>
            <label htmlFor="login-account" className="mb-1 block text-xs font-medium text-zinc-500">Role or department</label>
            <select id="login-account" className="input w-full" value={account} required
              onChange={(event) => {
                setAccount(event.target.value)
                setPassword(event.target.value === 'custom' ? '' : DEMO_PASSWORD)
                setError(null)
              }}>
              <option value="" disabled>Select an account</option>
              <option value="superadmin">Super Admin</option>
              {DEMO_PASSWORD && <option value="superadmin_readonly">Super Admin (view only)</option>}
              <option value="resolver">Addressal Officer (Central Desk)</option>
              <optgroup label="Department Resolver Officers">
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
          <div>
              <label htmlFor="login-password" className="mb-1 block text-xs font-medium text-zinc-500">{t.auth.password}</label>
              <input id="login-password" type="password" value={password}
                onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
                className="input w-full" required />
              {DEMO_PASSWORD && !custom && (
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
          <a href="/public/ai-logs" className="mt-5 inline-block text-sm font-medium text-[#3d489f] underline underline-offset-4">Public AI Transparency</a>
        </div>
      </section>
    </main>
  )
}
