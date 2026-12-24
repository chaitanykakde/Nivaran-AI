import { useState } from 'react'
import {
  UserPlus,
  CheckCircle2,
  RotateCcw,
  XCircle,
  Flag,
  Lock,
  X,
} from 'lucide-react'
import type { Grievance, Priority } from '../lib/types'
import { PRIORITY_VALUES } from '../lib/types'
import { actionGate } from '../lib/policy'
import { useStore } from '../lib/store'
import { useI18n } from '../i18n'
import { OFFICERS } from '../data/reference'

type Modal = 'assign' | 'resolve' | 'priority' | null

export function ActionBar({ g }: { g: Grievance }) {
  const { assign, resolve, reopen, close, setPriority } = useStore()
  const { t, priorityLabel } = useI18n()
  const gate = actionGate(g)
  const [modal, setModal] = useState<Modal>(null)
  const [officer, setOfficer] = useState(OFFICERS[0])
  const [note, setNote] = useState('')
  const [priority, setPriorityVal] = useState<Priority>(g.priority)

  const close_ = () => {
    setModal(null)
    setNote('')
  }

  return (
    <div className="card p-5">
      <h3 className="mb-1 text-sm font-semibold text-zinc-900 dark:text-zinc-100">
        {t.detail.actionsTitle}
      </h3>

      {gate.lockReason && (
        <div className="mb-3 flex items-start gap-2 rounded-lg border border-brand-200 bg-brand-50 p-3 text-xs text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
          <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{gate.lockReason}</span>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" disabled={!gate.canAssign} onClick={() => setModal('assign')}>
          <UserPlus className="h-4 w-4" />
          {t.actions.assign}
        </button>
        <button className="btn-ghost" disabled={!gate.canResolve} onClick={() => setModal('resolve')}>
          <CheckCircle2 className="h-4 w-4" />
          {t.actions.resolve}
        </button>
        <button className="btn-ghost" disabled={!gate.canChangePriority} onClick={() => setModal('priority')}>
          <Flag className="h-4 w-4" />
          {t.actions.changePriority}
        </button>
        <button className="btn-ghost" disabled={!gate.canReopen} onClick={() => reopen(g.grievance_id)}>
          <RotateCcw className="h-4 w-4" />
          {t.actions.reopen}
        </button>
        <button
          className="btn-danger"
          disabled={!gate.canClose}
          onClick={() => close(g.grievance_id)}
          title={!gate.canClose && gate.lockReason ? gate.lockReason : undefined}
        >
          <XCircle className="h-4 w-4" />
          {t.actions.close}
        </button>
      </div>

      {/* Assign modal */}
      {modal === 'assign' && (
        <ModalShell title={t.actions.assignTitle} onClose={close_}>
          <label className="mb-1 block text-xs font-medium text-zinc-500">{t.actions.selectOfficer}</label>
          <select value={officer} onChange={(e) => setOfficer(e.target.value)} className="input mb-4 w-full">
            {OFFICERS.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
          <ModalActions
            onCancel={close_}
            onConfirm={() => {
              assign(g.grievance_id, { assigned_officer: officer })
              close_()
            }}
            confirmLabel={t.actions.confirm}
            cancelLabel={t.actions.cancel}
          />
        </ModalShell>
      )}

      {/* Resolve modal — note is mandatory (policy lock requires it) */}
      {modal === 'resolve' && (
        <ModalShell title={t.actions.resolveTitle} onClose={close_}>
          {gate.lockReason && (
            <div className="mb-3 rounded-lg border border-brand-200 bg-brand-50 p-2.5 text-xs text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
              {t.actions.lockedNote}
            </div>
          )}
          <label className="mb-1 block text-xs font-medium text-zinc-500">{t.actions.resolutionNote}</label>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder={t.actions.resolutionPlaceholder}
            rows={4}
            className="input mb-4 w-full resize-none py-2"
          />
          <ModalActions
            onCancel={close_}
            onConfirm={() => {
              resolve(g.grievance_id, { resolution_text: note.trim() })
              close_()
            }}
            confirmDisabled={note.trim().length < 5}
            confirmLabel={t.actions.confirm}
            cancelLabel={t.actions.cancel}
          />
        </ModalShell>
      )}

      {/* Priority modal */}
      {modal === 'priority' && (
        <ModalShell title={t.actions.priorityTitle} onClose={close_}>
          <div className="mb-4 grid grid-cols-2 gap-2">
            {PRIORITY_VALUES.map((p) => (
              <button
                key={p}
                onClick={() => setPriorityVal(p)}
                className={`rounded-lg border px-3 py-2 text-sm font-medium transition ${
                  priority === p
                    ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300'
                    : 'border-zinc-200 text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800'
                }`}
              >
                {priorityLabel(p)}
              </button>
            ))}
          </div>
          <ModalActions
            onCancel={close_}
            onConfirm={() => {
              setPriority(g.grievance_id, priority)
              close_()
            }}
            confirmLabel={t.actions.confirm}
            cancelLabel={t.actions.cancel}
          />
        </ModalShell>
      )}
    </div>
  )
}

function ModalShell({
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

function ModalActions({
  onCancel,
  onConfirm,
  confirmDisabled,
  confirmLabel,
  cancelLabel,
}: {
  onCancel: () => void
  onConfirm: () => void
  confirmDisabled?: boolean
  confirmLabel: string
  cancelLabel: string
}) {
  return (
    <div className="flex justify-end gap-2">
      <button className="btn-ghost" onClick={onCancel}>
        {cancelLabel}
      </button>
      <button className="btn-primary" onClick={onConfirm} disabled={confirmDisabled}>
        {confirmLabel}
      </button>
    </div>
  )
}
