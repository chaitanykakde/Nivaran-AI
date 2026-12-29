import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import EvaluatorTelemetry from './pages/EvaluatorTelemetry'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/public/telemetry/:id?" element={<EvaluatorTelemetry />} />
        <Route path="*" element={<Navigate replace to="/public/telemetry" />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
