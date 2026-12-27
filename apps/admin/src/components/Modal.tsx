import { useState } from 'react'
import { X, Loader2 } from 'lucide-react'
import { useI18n } from '../i18n'

export function ModalShell({
  title,
  children,
  onClose,
}: {
  title: string
  children: React.ReactNode
  onClose: () => void
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 animate-fade-in bg-zinc-900/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-md animate-scale-in rounded-2xl border border-zinc-200 bg-white p-5 shadow-2xl dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mb-4 flex items-center justify-between">
          <h4 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">{title}</h4>
          <button onClick={onClose} className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800">
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

/**
 * Note modal — collects a free-text note (e.g. a resolution note) and runs an
 * async confirm handler, showing an in-flight spinner and surfacing errors.
 */
export function NoteModal({
  title,
  label,
  hint,
  placeholder,
  minLength = 3,
  confirmLabel,
  onConfirm,
  onClose,
}: {
  title: string
  label: string
  hint?: string
  placeholder?: string
  minLength?: number
  confirmLabel: string
  onConfirm: (note: string) => Promise<void>
  onClose: () => void
}) {
  const { t } = useI18n()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async () => {
    setBusy(true)
    setError(null)
    try {
      await onConfirm(note.trim())
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Action failed')
      setBusy(false)
    }
  }

  return (
    <ModalShell title={title} onClose={onClose}>
      {hint && (
        <p className="mb-3 rounded-lg border border-brand-200 bg-brand-50 p-2.5 text-xs text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
          {hint}
        </p>
      )}
      <label className="mb-1 block text-xs font-medium text-zinc-500">{label}</label>
      <textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder={placeholder}
        rows={4}
        className="input mb-3 w-full resize-none py-2"
        autoFocus
      />
      {error && (
        <p className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {error}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <button className="btn-ghost" onClick={onClose} disabled={busy}>
          {t.actions.cancel}
        </button>
        <button className="btn-primary" onClick={run} disabled={busy || note.trim().length < minLength}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}
          {confirmLabel}
        </button>
      </div>
    </ModalShell>
  )
}
