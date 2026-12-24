import { useState } from 'react'
import { Header, type Tab } from './components/Header'
import { ReportView } from './components/ReportView'
import { StatusView } from './components/StatusView'
import { useI18n } from './i18n/useI18n'

export default function App() {
  const { t } = useI18n()
  const [tab, setTab] = useState<Tab>('report')
  const [prefillStatusId, setPrefillStatusId] = useState<string | null>(null)

  function goToStatus(id: string) {
    setPrefillStatusId(id)
    setTab('status')
  }

  return (
    <div className="flex min-h-full flex-col">
      {/* Ambient background accents */}
      <div
        className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
        aria-hidden="true"
      >
        <div className="absolute -left-24 -top-24 h-72 w-72 rounded-full bg-brand-300/25 blur-3xl dark:bg-brand-800/15" />
        <div className="absolute -right-24 top-44 h-72 w-72 rounded-full bg-brand-400/15 blur-3xl dark:bg-brand-900/20" />
      </div>

      <Header tab={tab} onTab={setTab} />

      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6 sm:px-6 sm:py-10">
        <div className="card p-4 sm:p-7">
          <div key={tab} className="animate-fadeup">
            {tab === 'report' ? (
              <ReportView onCheckStatus={goToStatus} />
            ) : (
              <StatusView prefillId={prefillStatusId} />
            )}
          </div>
        </div>
      </main>

      <footer className="mx-auto w-full max-w-3xl px-4 pb-8 text-center text-xs text-slate-400 sm:px-6">
        <p>
          <span className="font-semibold text-slate-500 dark:text-slate-400">
            {t('appName')}
          </span>{' '}
          — {t('poweredBy')}
        </p>
      </footer>
    </div>
  )
}
