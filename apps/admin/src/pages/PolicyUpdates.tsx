import { useEffect, useState } from 'react'
import { useAuth } from '../lib/auth'
import { API_BASE } from '../lib/config'

type State = { version: string | null; application_status?: string; checksum?: string }
type Preview = { checksum: string; active_version: string | null; [key: string]: unknown }

export default function PolicyUpdates() {
  const { session, isReadOnly } = useAuth()
  const [active, setActive] = useState<State | null>(null)
  const [version, setVersion] = useState('V2')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [report, setReport] = useState<unknown>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function request(path: string, init?: RequestInit) {
    const response = await fetch(`${API_BASE}/api/officer/policies${path}`, {
      ...init, headers: { Authorization: `Bearer ${session?.token}`, ...init?.headers },
    })
    const body = await response.json()
    if (!response.ok) {
      setReport(body)
      throw new Error(typeof body.detail === 'string' ? body.detail : 'Policy request failed. Review the validation report below.')
    }
    return body
  }
  async function run(action: () => Promise<void>) {
    setBusy(true); setError('')
    try { await action() } catch (e) { setError(e instanceof Error ? e.message : 'Request failed') }
    finally { setBusy(false) }
  }
  useEffect(() => { void run(async () => { setActive(await request('/active')); setReport(await request('/history')) }) }, [session?.token])
  return <main className="p-6 space-y-5">
    <h1 className="text-2xl font-semibold">Policy updates</h1>
    <p>Active policy: <strong>{active?.version ?? 'Legacy catalog'}</strong> · Application: {active?.application_status ?? '—'}</p>
    <p>Upload the four configuration CSVs together. Activate V2, V3 and V4 in order. Open cases retain their reference and history; field work returns for review.</p>
    <form className="space-y-3" onSubmit={e => {
      e.preventDefault(); const data = new FormData(e.currentTarget)
      setPreview(null)
      void run(async () => { setReport(await request('/import', { method: 'POST', body: data })); setPreview(await request(`/${version}/preview`)) })
    }}>
      <label>Version <select disabled={busy} name="version" value={version} onChange={e => { setVersion(e.target.value); setPreview(null) }}>
        {['V2','V3','V4'].map(value => <option key={value}>{value}</option>)}
      </select></label>
      <label className="block">Four configuration CSV files <input name="files" type="file" accept=".csv" required multiple disabled={busy || isReadOnly} /></label>
      <button className="rounded border px-4 py-2" disabled={busy || isReadOnly}>Validate and preview</button>
      <button className="rounded border px-4 py-2 ml-2" disabled={busy} type="button" onClick={() => void run(async () => { setPreview(await request(`/${version}/preview`)) })}>Preview stored version</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {preview && <section><h2 className="font-semibold">Review changes before activation</h2>
      <pre className="overflow-auto max-h-96 text-xs p-4 border">{JSON.stringify(preview,null,2)}</pre>
      <button className="rounded bg-brand-700 text-white px-4 py-2 mt-3" disabled={busy || !active || isReadOnly} onClick={() => void run(async () => {
        const result = await request(`/${version}/activate`, { method: 'POST', headers: { 'Content-Type':'application/json' }, body: JSON.stringify({ checksum: preview.checksum, expected_active_version: preview.active_version }) })
        setActive(await request('/active')); setReport(result); setPreview(null)
      })}>Activate reviewed {version}</button>
    </section>}
    <section><h2 className="font-semibold">Validation and application report</h2><pre className="overflow-auto max-h-96 text-xs p-4 border">{JSON.stringify(report,null,2)}</pre></section>
  </main>
}
