import { useEffect, useId, useRef, useState } from 'react'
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
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useEffect(()=>{dialog.current?.showModal()},[])
  return (
    <dialog ref={dialog} className="console-dialog" aria-labelledby={titleId}
      onCancel={event=>{event.preventDefault();onClose()}}
      onClick={event=>{if(event.target===event.currentTarget)onClose()}}>
      <div className="console-dialog-content">
        <header><h2 id={titleId}>{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close dialog"><X size={18}/></button>
        </header>
        {children}
      </div>
    </dialog>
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
