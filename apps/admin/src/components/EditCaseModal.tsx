import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import { useReference } from '../lib/reference'
import type { CaseDetail, CaseEdit } from '../lib/types'
import { ModalShell } from './Modal'

/** Super admin correction of what the citizen reported. Sends only what changed. */
export function EditCaseModal({
  g,
  onSave,
  onClose,
}: {
  g: CaseDetail
  onSave: (edit: CaseEdit) => Promise<void>
  onClose: () => void
}) {
  const { categories, talukas } = useReference()
  const original = {
    complaint_text: g.complaint_text ?? '',
    category_id: g.category_id,
    taluka_id: g.taluka_id ?? '',
    locality: g.locality ?? '',
    address: g.address ?? '',
    nearby_landmark: g.nearby_landmark ?? '',
  }
  const [form, setForm] = useState(original)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const keys = Object.keys(original) as (keyof typeof original)[]
  const changed = keys.filter((k) => form[k].trim() !== original[k].trim())
  const update = (k: keyof typeof original) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }))

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      await onSave({ ...Object.fromEntries(changed.map((k) => [k, form[k].trim()])), reason: reason.trim() })
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save')
      setBusy(false)
    }
  }

  const label = 'mb-1 block text-xs font-medium text-zinc-500'
  return (
    <ModalShell title={`Edit #${g.grievance_id}`} onClose={onClose}>
      <div className="max-h-[70vh] space-y-3 overflow-y-auto pr-1">
        <label className="block">
          <span className={label}>Complaint</span>
          <textarea rows={4} className="input w-full py-2" value={form.complaint_text} onChange={update('complaint_text')} />
        </label>
        <label className="block">
          <span className={label}>Category</span>
          <select className="input w-full" value={form.category_id} onChange={update('category_id')}>
            {categories.map((c) => (
              <option key={c.category_id} value={c.category_id}>
                {c.category_id} · {c.label}
              </option>
            ))}
          </select>
          <span className="mt-1 block text-[11px] text-zinc-500">
            This does not move the case. Use “Forward to department” for that.
          </span>
        </label>
        <label className="block">
          <span className={label}>Taluka</span>
          <select className="input w-full" value={form.taluka_id} onChange={update('taluka_id')}>
            {!original.taluka_id && <option value="">Not set</option>}
            {talukas.map((x) => (
              <option key={x.taluka_id} value={x.taluka_id}>
                {x.taluka_name}
              </option>
            ))}
          </select>
        </label>
        {(
          [
            ['locality', 'Area or village'],
            ['address', 'Address'],
            ['nearby_landmark', 'Nearby landmark'],
          ] as const
        ).map(([k, text]) => (
          <label key={k} className="block">
            <span className={label}>{text}</span>
            <input className="input w-full" value={form[k]} onChange={update(k)} />
          </label>
        ))}
        <label className="block">
          <span className={label}>Reason for the change (kept in the audit trail)</span>
          <input className="input w-full" value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {error && <p className="text-xs text-red-600 dark:text-red-400">{error}</p>}
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <button className="btn-ghost" onClick={onClose}>
          Cancel
        </button>
        <button className="btn-primary" disabled={busy || !changed.length || reason.trim().length < 3} onClick={save}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          Save changes
        </button>
      </div>
    </ModalShell>
  )
}
