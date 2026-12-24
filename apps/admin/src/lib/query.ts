// ---------------------------------------------------------------------------
// Pure client-side query engine — mirrors what the backend list/stats
// endpoints do (filter → sort → paginate, aggregate stats). Operates on an
// in-memory snapshot so the UI reflects live local actions immediately.
// ---------------------------------------------------------------------------

import type {
  Grievance,
  GrievanceListFilters,
  GrievanceRow,
  Paginated,
  StatsResponse,
  GrievanceStatus,
} from './types'
import { isSlaBreached, toRow } from './format'
import { categoryLabel, departmentName } from '../data/reference'

export function filterGrievances(all: Grievance[], f: GrievanceListFilters): Grievance[] {
  const q = f.q?.trim().toLowerCase()
  return all.filter((g) => {
    if (f.status && g.status !== f.status) return false
    if (f.category_id && g.category_id !== f.category_id) return false
    if (f.department_id && g.responsible_department_id !== f.department_id) return false
    if (f.taluka && g.broad_location_taluka !== f.taluka) return false
    if (f.priority && g.priority !== f.priority) return false
    if (typeof f.human_review === 'boolean' && g.human_review !== f.human_review) return false
    if (f.date_from && new Date(g.submitted_at) < new Date(f.date_from)) return false
    if (f.date_to && new Date(g.submitted_at) > new Date(`${f.date_to}T23:59:59`)) return false
    if (q) {
      const hay = `${g.grievance_id} ${g.category_label} ${g.scrubbed_summary} ${g.broad_location_taluka} ${g.department_name}`.toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })
}

const PRIORITY_RANK: Record<string, number> = { LOW: 0, MEDIUM: 1, HIGH: 2, CRITICAL: 3 }

export function sortGrievances(items: Grievance[], sort = '-submitted_at'): Grievance[] {
  const desc = sort.startsWith('-')
  const key = desc ? sort.slice(1) : sort
  const dir = desc ? -1 : 1
  const cmp = (a: Grievance, b: Grievance): number => {
    switch (key) {
      case 'priority':
        return (PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]) * dir
      case 'updated_at':
        return (+new Date(a.updated_at) - +new Date(b.updated_at)) * dir
      case 'status':
        return a.status.localeCompare(b.status) * dir
      case 'grievance_id':
        return a.grievance_id.localeCompare(b.grievance_id) * dir
      case 'category':
        return a.category_label.localeCompare(b.category_label) * dir
      case 'taluka':
        return a.broad_location_taluka.localeCompare(b.broad_location_taluka) * dir
      case 'submitted_at':
      default:
        return (+new Date(a.submitted_at) - +new Date(b.submitted_at)) * dir
    }
  }
  return [...items].sort(cmp)
}

export function paginate(all: Grievance[], f: GrievanceListFilters): Paginated<GrievanceRow> {
  const page = Math.max(1, f.page ?? 1)
  const pageSize = Math.min(100, Math.max(1, f.page_size ?? 20))
  const filtered = sortGrievances(filterGrievances(all, f), f.sort ?? '-submitted_at')
  const total = filtered.length
  const start = (page - 1) * pageSize
  const items = filtered.slice(start, start + pageSize).map(toRow)
  return { items, page, page_size: pageSize, total }
}

const EMPTY_STATUS: Record<GrievanceStatus, number> = {
  SUBMITTED: 0,
  IN_REVIEW: 0,
  RESOLVED: 0,
  DISPUTED: 0,
  CLOSED: 0,
}

export function computeStats(all: Grievance[], incidentCount: number): StatsResponse {
  const by_status = { ...EMPTY_STATUS }
  const catCount = new Map<string, number>()
  const deptCount = new Map<string, number>()
  let human_review_queue = 0
  let sla_breaches = 0

  for (const g of all) {
    by_status[g.status] += 1
    catCount.set(g.category_id, (catCount.get(g.category_id) ?? 0) + 1)
    deptCount.set(g.responsible_department_id, (deptCount.get(g.responsible_department_id) ?? 0) + 1)
    if (g.human_review && (g.status === 'SUBMITTED' || g.status === 'IN_REVIEW')) human_review_queue += 1
    if (isSlaBreached(g)) sla_breaches += 1
  }

  const by_category = [...catCount.entries()]
    .map(([category_id, count]) => ({ category_id, label: categoryLabel(category_id), count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 8)

  const by_department = [...deptCount.entries()]
    .map(([department_id, count]) => ({ department_id, label: departmentName(department_id), count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 8)

  // 14-day trend of submissions vs resolutions.
  const trend = buildTrend(all, 14)

  return {
    by_status,
    by_category,
    by_department,
    human_review_queue,
    sla_breaches,
    trend,
    totals: { grievances: all.length, incidents: incidentCount },
  }
}

function dayKey(d: Date): string {
  return d.toISOString().slice(0, 10)
}

function buildTrend(all: Grievance[], days: number): StatsResponse['trend'] {
  const end = new Date('2026-12-24T00:00:00+05:30')
  const buckets: Record<string, { submitted: number; resolved: number }> = {}
  const order: string[] = []
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(end.getTime() - i * 86_400_000)
    const k = dayKey(d)
    buckets[k] = { submitted: 0, resolved: 0 }
    order.push(k)
  }
  for (const g of all) {
    const sk = dayKey(new Date(g.submitted_at))
    if (buckets[sk]) buckets[sk].submitted += 1
    if (g.resolved_at) {
      const rk = dayKey(new Date(g.resolved_at))
      if (buckets[rk]) buckets[rk].resolved += 1
    }
  }
  return order.map((date) => ({ date, ...buckets[date] }))
}
