import { useEffect, useState } from 'react'
import { Header, type Tab } from './components/Header'
import { ReportView } from './components/ReportView'
import { StatusView } from './components/StatusView'
import { AccountView } from './components/AccountView'
import { useI18n } from './i18n/useI18n'
import { HandIcon, ShieldIcon } from './components/icons'

/** A password-reset link lands as ?token=… — read it once, then clean the URL. */
function readResetToken(): string | null {
  try {
    const params = new URLSearchParams(window.location.search)
    const token = params.get('token')
    if (token) {
      params.delete('token')
      const qs = params.toString()
      window.history.replaceState(
        {},
        '',
        window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash,
      )
    }
    return token
  } catch {
    return null
  }
}

export default function App() {
  const { t } = useI18n()
  const [resetToken] = useState<string | null>(readResetToken)
  const [tab, setTab] = useState<Tab>(resetToken ? 'account' : 'report')
  const [prefillStatusId, setPrefillStatusId] = useState<string | null>(null)

  // Deep link straight to the reset screen when a token is present.
  useEffect(() => {
    if (resetToken) setTab('account')
  }, [resetToken])

  function goToStatus(id: string) {
    setPrefillStatusId(id)
    setTab('status')
  }

  const steps = [
    { n: '1', title: t('how1Title'), body: t('how1Body') },
    { n: '2', title: t('how2Title'), body: t('how2Body') },
    { n: '3', title: t('how3Title'), body: t('how3Body') },
  ]

  return (
    <div className="flex min-h-full flex-col">
      <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden" aria-hidden="true">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(79,70,229,0.16),transparent_42%),radial-gradient(circle_at_bottom_right,rgba(14,116,144,0.12),transparent_38%)]" />
        <div className="absolute -left-24 -top-24 h-80 w-80 rounded-full bg-brand-300/20 blur-3xl dark:bg-brand-800/20" />
        <div className="absolute -right-16 top-52 h-72 w-72 rounded-full bg-cyan-300/15 blur-3xl dark:bg-cyan-900/20" />
      </div>

      <Header tab={tab} onTab={setTab} />

      <div className="flex items-center justify-center gap-2 border-b border-brand-100 bg-brand-50/80 px-4 py-2 text-center text-xs font-semibold tracking-wide text-brand-800 dark:border-brand-900/40 dark:bg-brand-950/40 dark:text-brand-200">
        <span className="relative flex h-1.5 w-1.5" aria-hidden="true">
          <span className="absolute inline-flex h-full w-full rounded-full bg-brand-500/60 motion-safe:animate-ping" />
          <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-brand-600" />
        </span>
        {t('civicBanner')}
      </div>

      <main className="mx-auto grid w-full max-w-6xl flex-1 gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section className="card min-h-[70vh] p-4 shadow-card-hover sm:p-8">
          <div key={tab} className="animate-fadeup">
            {tab === 'report' ? (
              <ReportView onCheckStatus={goToStatus} />
            ) : tab === 'status' ? (
              <StatusView prefillId={prefillStatusId} />
            ) : (
              <AccountView resetToken={resetToken} onCheckStatus={goToStatus} />
            )}
          </div>
        </section>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          <div className="card overflow-hidden">
            <div className="bg-gradient-to-br from-brand-700 to-brand-900 px-5 py-5 text-white">
              <div className="flex items-center gap-3">
                <span className="grid h-11 w-11 place-items-center rounded-2xl bg-white/15">
                  <HandIcon width={22} height={22} strokeWidth={1.7} />
                </span>
                <div>
                  <div className="text-sm font-extrabold">{t('orgName')}</div>
                  <div className="text-xs text-brand-100">{t('howTitle')}</div>
                </div>
              </div>
            </div>
            <ol className="space-y-4 px-5 py-5">
              {steps.map((step) => (
                <li key={step.n} className="flex gap-3">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-50 text-xs font-bold text-brand-700 ring-1 ring-inset ring-brand-100 dark:bg-brand-950/60 dark:text-brand-300 dark:ring-brand-900/60">
                    {step.n}
                  </span>
                  <div>
                    <div className="text-sm font-semibold text-slate-900 dark:text-white">{step.title}</div>
                    <p className="mt-0.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{step.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>

          <div className="card p-5">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
              <ShieldIcon width={16} height={16} />
              {t('helpTitle')}
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{t('helpBody')}</p>
            <p className="mt-3 text-xs font-medium text-brand-700 dark:text-brand-300">{t('langsNote')}</p>
          </div>
        </aside>
      </main>

      <footer className="mx-auto w-full max-w-6xl px-4 pb-8 text-center text-xs text-slate-400 sm:px-6">
        <p>
          <span className="font-semibold text-slate-500 dark:text-slate-400">{t('appName')}</span> — {t('poweredBy')}
        </p>
      </footer>
    </div>
  )
}
