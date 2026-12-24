import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import { ActionToast } from './components/common'
import Dashboard from './pages/Dashboard'
import GrievancesList from './pages/GrievancesList'
import CaseDetail from './pages/CaseDetail'
import Incidents from './pages/Incidents'
import IncidentDetail from './pages/IncidentDetail'
import Logs from './pages/Logs'
import Settings from './pages/Settings'

export default function App() {
  return (
    <>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/grievances" element={<GrievancesList />} />
          <Route path="/grievances/:id" element={<CaseDetail />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/incidents/:id" element={<IncidentDetail />} />
          <Route path="/logs" element={<Logs />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
      <ActionToast />
    </>
  )
}
