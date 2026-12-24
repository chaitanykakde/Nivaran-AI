// ---------------------------------------------------------------------------
// Policy locks (docs/ADMIN_DASHBOARD_ARCHITECTURE.md §6/§7).
//
// Sensitive / identity-hiding / auto_resolution_allowed=false cases require
// mandatory human review and must NEVER be auto-resolved or auto-closed.
// The dashboard greys out Resolve/Close for these; the backend ALSO enforces
// it server-side (this is a UX mirror, not the only gate).
// ---------------------------------------------------------------------------

import type { Grievance } from './types'
import { getCategory } from '../data/reference'

export interface ActionGate {
  canAssign: boolean
  canChangePriority: boolean
  canResolve: boolean
  canClose: boolean
  canReopen: boolean
  /** Why resolve/close is locked, for the UI note. */
  lockReason: string | null
}

export function actionGate(g: Grievance): ActionGate {
  const cat = getCategory(g.category_id)
  const policyLocked =
    g.sensitive ||
    g.identity_hiding ||
    g.human_review ||
    (cat ? !cat.auto_resolution_allowed : false)

  const terminal = g.status === 'CLOSED'

  // Resolve requires a resolution note (handled in UI). Policy-locked cases are
  // never auto-resolved: an officer may still record a manual resolution WITH a
  // note + explicit action, but auto-close stays disabled.
  return {
    canAssign: !terminal,
    canChangePriority: !terminal,
    // Policy-locked cases: allow a manual, note-backed resolution only; the UI
    // forces the note and labels it "human review". We keep the button enabled
    // so officers can act, but auto/quick close is blocked below.
    canResolve: !terminal && g.status !== 'RESOLVED',
    // Auto-close is blocked outright for policy-locked cases.
    canClose: !terminal && !policyLocked && g.status === 'RESOLVED',
    canReopen: g.status === 'DISPUTED' || g.status === 'RESOLVED' || g.status === 'CLOSED',
    lockReason: policyLocked
      ? 'Human review required (sensitive / identity-hiding category) — auto-close disabled; a resolution note is mandatory.'
      : null,
  }
}
