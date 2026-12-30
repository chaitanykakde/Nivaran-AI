import Escalations from './pages/Escalations'
import PolicyUpdates from './pages/PolicyUpdates'
import { lazy, Suspense } from 'react'
import { Routes, Route, Navigate, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { ActionToast } from './components/common'
import { useAuth } from './lib/auth'
import { LOCAL_DEMO } from './lib/config'
import { useLiveUpdates } from './lib/live'
import { useI18n } from './i18n'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import GrievancesList from './pages/GrievancesList'
import CaseDetail from './pages/CaseDetail'
import Incidents from './pages/Incidents'
import Cases from './pages/Cases'
import Logs from './pages/Logs'
import Settings from './pages/Settings'
import IncidentDesks from './pages/IncidentDesks'
import PublicAILogs from './pages/PublicAILogs'

const SystemTelemetry = lazy(() => import('./pages/SystemTelemetry'))

const EvaluatorTelemetry = lazy(() => import('./pages/EvaluatorTelemetry'))

/** Full-screen boot splash shown while auto sign-in is in flight. */
function BootSplash() {
  const { t } = useI18n()
  return (
    <div className="flex h-full items-center justify-center bg-zinc-50 dark:bg-zinc-950">
      <div className="flex flex-col items-center gap-4">
        <div className="h-9 w-9 animate-spin rounded-full border-[3px] border-zinc-300 border-t-brand-600 dark:border-zinc-700 dark:border-t-brand-500" />
        <p className="text-sm text-zinc-500">{t.auth.autoSigningIn}</p>
      </div>
    </div>
  )
}

export default function App() {
  const location = useLocation()
  if (/^\/public\/telemetry(?:\/|$)/.test(location.pathname)) return <Suspense fallback={<div role="status">Loading telemetry…</div>}>
    <Routes><Route path="/public/telemetry/:id?" element={<EvaluatorTelemetry />} /></Routes>
  </Suspense>
  return <OfficerApp />
}

function OfficerApp() {
  const { status, session, isSuperAdmin } = useAuth()
  useLiveUpdates(session?.token)
  const location = useLocation()
  if (/^\/public\/ai-logs(?:\/|$)/.test(location.pathname)) return <Routes><Route path="/public/ai-logs/:code?" element={<PublicAILogs />} /></Routes>

  if (status === 'booting') return <BootSplash />
  if (session?.role === 'OFFICER' && location.pathname === '/addressal/official-notices') {
    return <Navigate to="/resolver/official-notices" replace />
  }
  if (session?.role === 'RESOLVING_OFFICER' && location.pathname === '/resolver/official-notices') {
    return <Navigate to="/addressal/official-notices" replace />
  }
  const expectedDeskRole = location.pathname.startsWith('/addressal/') ? 'RESOLVING_OFFICER'
    : location.pathname.startsWith('/resolver/') ? 'OFFICER' : null
  const incidentDesks = !!expectedDeskRole || LOCAL_DEMO || import.meta.env.VITE_INCIDENT_DESKS === 'true'
  const legacyGrievancePage = /^\/grievances(?:\/|$)/.test(location.pathname)
  const pickingAccount = location.pathname === '/accounts' || location.pathname === '/login'
  if (!session || status === 'anon' || pickingAccount || (incidentDesks && expectedDeskRole && session.role !== expectedDeskRole)) {
    return <Login key={location.pathname} />
  }
  if (incidentDesks && !legacyGrievancePage && (session.role === 'RESOLVING_OFFICER' || session.role === 'OFFICER')) {
    return <IncidentDesks key={session.token} central={session.role === 'RESOLVING_OFFICER'} />
  }

  // Super Admin lands on analytics; officers land on the incident queue.
  const home = isSuperAdmin ? '/dashboard' : '/incidents'

  return (
    <>
      <Layout key={session.token}>
        <Routes>
          <Route path="/" element={<Navigate to={home} replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/system-telemetry" element={isSuperAdmin ? <Suspense fallback={<p role="status">Loading telemetry…</p>}><SystemTelemetry /></Suspense> : <Navigate to={home} replace />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/grievances" element={<GrievancesList />} />
          <Route path="/grievances/:id" element={<CaseDetail />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/activity" element={<Logs />} />
          <Route path="/escalations" element={<Escalations />} />
          <Route path="/policies" element={<PolicyUpdates />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/login" element={<Navigate to={home} replace />} />
          <Route path="*" element={<Navigate to={home} replace />} />
        </Routes>
      </Layout>
      <ActionToast />
    </>
  )
}
