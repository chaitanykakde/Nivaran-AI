// ---------------------------------------------------------------------------
// Local in-memory store — the single source of truth for the DEMO.
//
// Holds a mutable copy of the seed data and exposes "human-look" actions
// (assign / resolve / reopen / close / change priority) that update state and
// append an officer audit entry so the console feels live without a backend.
//
// Each action mirrors a real admin endpoint (see src/lib/adminApi.ts). To wire
// the real API later, swap the bodies here for adminApi calls + cache
// invalidation — the component contracts stay identical.
// ---------------------------------------------------------------------------

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import type { AuditEntry, Grievance, Incident } from './types'
import { loadSeedGrievances, loadSeedIncidents } from '../data/seed'

const DEMO_OFFICER = 'you@officer.nmc.gov.in'

function nowIso(): string {
  return new Date().toISOString()
}

function appendAudit(g: Grievance, action: string, detail: string): Grievance {
  const entry: AuditEntry = {
    id: `${g.grievance_id}-live-${g.audit.length}-${Date.now()}`,
    actor: 'officer',
    action,
    detail,
    created_at: nowIso(),
  }
  return { ...g, audit: [entry, ...g.audit], updated_at: nowIso() }
}

export interface AssignInput {
  assigned_officer: string
}
export interface ResolveInput {
  resolution_text: string
}

interface StoreValue {
  grievances: Grievance[]
  incidents: Incident[]
  getGrievance: (id: string) => Grievance | undefined
  getIncident: (id: string) => Incident | undefined
  /** Toast-style feedback string set by the last action. */
  lastAction: string | null
  assign: (id: string, input: AssignInput) => void
  resolve: (id: string, input: ResolveInput) => void
  reopen: (id: string) => void
  close: (id: string) => void
  setPriority: (id: string, priority: Grievance['priority']) => void
  setStatus: (id: string, status: Grievance['status']) => void
}

const Ctx = createContext<StoreValue | null>(null)

export function StoreProvider({ children }: { children: ReactNode }) {
  const [grievances, setGrievances] = useState<Grievance[]>(() => loadSeedGrievances())
  const [incidents] = useState<Incident[]>(() => loadSeedIncidents())
  const [lastAction, setLastAction] = useState<string | null>(null)

  const update = useCallback(
    (id: string, fn: (g: Grievance) => Grievance, message: string) => {
      setGrievances((prev) => prev.map((g) => (g.grievance_id === id ? fn(g) : g)))
      setLastAction(message)
    },
    [],
  )

  const assign = useCallback(
    (id: string, input: AssignInput) => {
      update(
        id,
        (g) => {
          const next = appendAudit(
            { ...g, assigned_officer: input.assigned_officer },
            'assigned',
            `Assigned to ${input.assigned_officer}.`,
          )
          return g.status === 'SUBMITTED' ? { ...next, status: 'IN_REVIEW' } : next
        },
        `Assigned ${id} to ${input.assigned_officer}`,
      )
    },
    [update],
  )

  const resolve = useCallback(
    (id: string, input: ResolveInput) => {
      update(
        id,
        (g) =>
          appendAudit(
            {
              ...g,
              status: 'RESOLVED',
              resolved_at: nowIso(),
              resolution_text: input.resolution_text,
            },
            'grievance.resolved',
            `Resolved: ${input.resolution_text}`,
          ),
        `Marked ${id} as RESOLVED`,
      )
    },
    [update],
  )

  const reopen = useCallback(
    (id: string) => {
      update(
        id,
        (g) =>
          appendAudit(
            { ...g, status: 'IN_REVIEW', resolved_at: null },
            'grievance.reopened',
            'Case reopened for re-verification (DISPUTED → IN_REVIEW).',
          ),
        `Reopened ${id}`,
      )
    },
    [update],
  )

  const close = useCallback(
    (id: string) => {
      update(
        id,
        (g) => appendAudit({ ...g, status: 'CLOSED' }, 'grievance.closed', 'Case closed after confirmation.'),
        `Closed ${id}`,
      )
    },
    [update],
  )

  const setPriority = useCallback(
    (id: string, priority: Grievance['priority']) => {
      update(
        id,
        (g) => appendAudit({ ...g, priority }, 'priority.changed', `Priority changed to ${priority}.`),
        `Set ${id} priority to ${priority}`,
      )
    },
    [update],
  )

  const setStatus = useCallback(
    (id: string, status: Grievance['status']) => {
      update(
        id,
        (g) => appendAudit({ ...g, status }, 'status.changed', `Status changed to ${status}.`),
        `Set ${id} status to ${status}`,
      )
    },
    [update],
  )

  const byId = useMemo(() => new Map(grievances.map((g) => [g.grievance_id, g])), [grievances])
  const incById = useMemo(() => new Map(incidents.map((i) => [i.incident_id, i])), [incidents])

  const value: StoreValue = {
    grievances,
    incidents,
    getGrievance: (id) => byId.get(id),
    getIncident: (id) => incById.get(id),
    lastAction,
    assign,
    resolve,
    reopen,
    close,
    setPriority,
    setStatus,
  }

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useStore(): StoreValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useStore must be used within StoreProvider')
  return v
}

export { DEMO_OFFICER }
