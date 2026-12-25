// ---------------------------------------------------------------------------
// Toast + session activity log.
//
// showToast surfaces a transient confirmation (the "live" feel after an action).
// logActivity records the officer actions taken in THIS session (resolve /
// assign / reopen / incident close) so the Activity page can show a real,
// chronological trail of what the signed-in officer did against the live API.
// ---------------------------------------------------------------------------

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

export type ToastKind = 'success' | 'error'

export interface ActivityEntry {
  id: string
  action: string
  target: string
  detail: string
  officer: string
  created_at: string
}

interface ToastValue {
  toast: { message: string; kind: ToastKind } | null
  showToast: (message: string, kind?: ToastKind) => void
  activity: ActivityEntry[]
  logActivity: (e: Omit<ActivityEntry, 'id' | 'created_at'>) => void
}

const Ctx = createContext<ToastValue | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastValue['toast']>(null)
  const [activity, setActivity] = useState<ActivityEntry[]>([])

  const showToast = useCallback((message: string, kind: ToastKind = 'success') => {
    // Re-create the object each call so the toast re-triggers on repeat messages.
    setToast({ message, kind })
  }, [])

  const logActivity = useCallback((e: Omit<ActivityEntry, 'id' | 'created_at'>) => {
    setActivity((prev) => [
      { ...e, id: `${Date.now()}-${prev.length}`, created_at: new Date().toISOString() },
      ...prev,
    ])
  }, [])

  const value = useMemo<ToastValue>(
    () => ({ toast, showToast, activity, logActivity }),
    [toast, showToast, activity, logActivity],
  )

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useToast(): ToastValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useToast must be used within ToastProvider')
  return v
}
