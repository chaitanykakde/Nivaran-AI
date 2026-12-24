// ---------------------------------------------------------------------------
// Deterministic SEED data for the officer console demo.
//
// Generates ~50 realistic, PII-free grievances consistent with the schema and
// enums in docs/ADMIN_DASHBOARD_ARCHITECTURE.md §6. Everything here is
// synthetic — no real citizens, no real identities. Sensitive categories are
// masked (ANON-xxx, never a name) and flagged human_review=true.
//
// Seeded PRNG (mulberry32) ⇒ the exact same dataset on every load, so the demo
// is stable and screenshots are reproducible.
// ---------------------------------------------------------------------------

import type {
  AuditEntry,
  Grievance,
  GrievanceStatus,
  Incident,
  Precedent,
  Priority,
  PrivacyMode,
} from '../lib/types'
import { CATEGORIES, getCategory, departmentName, TALUKAS, OFFICERS } from './reference'

// --- Seeded RNG -------------------------------------------------------------

function mulberry32(seed: number) {
  let a = seed >>> 0
  return function () {
    a |= 0
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const rng = mulberry32(20260424)
const rand = () => rng()
const randInt = (min: number, max: number) => Math.floor(rand() * (max - min + 1)) + min
const pick = <T>(arr: T[]): T => arr[Math.floor(rand() * arr.length)]
const chance = (p: number) => rand() < p

// --- Time helpers -----------------------------------------------------------

const NOW = new Date('2026-12-24T09:30:00+05:30')
const DAY = 86_400_000

function iso(d: Date): string {
  return d.toISOString()
}
function daysAgo(days: number, jitterHours = 0): Date {
  return new Date(NOW.getTime() - days * DAY - jitterHours * 3_600_000)
}

// --- Realistic PII-free complaint snippets, keyed by category ---------------

const SUMMARY_BANK: Record<string, string[]> = {
  C001: [
    'Large pothole on the main approach road near the market has caused two-wheeler riders to skid; residents request urgent patching before it widens in the rains.',
    'Multiple potholes along the stretch leading to the bus stand are making the road nearly impassable for autos during peak hours.',
  ],
  C002: [
    'The footpath tiles outside the primary school are broken and uneven, forcing children to walk on the carriageway.',
  ],
  C003: [
    'A pipeline has been leaking continuously near the water tank for over a week, wasting water and flooding the lane.',
    'Visible pipeline leakage at the junction is reducing pressure for the surrounding houses; repair requested.',
  ],
  C004: [
    'No water supply in the locality for the last four days; tanker frequency is irregular and residents are struggling.',
  ],
  C005: [
    'Tap water has been coming out muddy and foul-smelling for three days; several households report stomach illness and want the supply tested.',
  ],
  C006: [
    'Household waste has not been collected for over a week; the ghanta-gadi has skipped this lane repeatedly.',
    'Door-to-door garbage collection has stopped in the area and families have no place to dispose of wet waste.',
  ],
  C007: [
    'The community garbage bin near the vegetable market is overflowing and spilling onto the road, attracting stray animals.',
  ],
  C008: [
    'A blocked drain near the low-lying houses overflows after every rain, pushing dirty water into ground-floor rooms.',
    'Open drain is clogged with silt and plastic; stagnant water is breeding mosquitoes and smells badly.',
  ],
  C009: [
    'The streetlights on the connecting road have been off for two weeks, making the stretch unsafe after dark.',
    'Several streetlights near the park are not working; residents avoid the route at night.',
  ],
  C010: [
    'Low-hanging and exposed electric wires near the shops pose a serious shock hazard, especially to children; urgent attention needed.',
  ],
  C011: [
    'The primary health centre is short-staffed and frequently out of basic medicines, forcing patients to travel to private clinics.',
  ],
  C012: [
    'The public toilet block near the market is in an unsafe, unhygienic condition with no water or cleaning for days.',
  ],
  C013: [
    'A caste/income certificate application submitted over a month ago is still pending with no status update at the office.',
  ],
  C014: [
    'A land record (7/12) shows the wrong holder name after an inheritance; resident requests correction and a revised extract.',
  ],
  C015: [
    'A gram panchayat service request for a basic civic repair has gone unanswered for weeks despite repeated visits.',
  ],
  C016: [
    'The neighbourhood park is unmaintained with overgrown grass and broken play equipment that is unsafe for children.',
  ],
  C017: [
    'A woman reports feeling unsafe due to repeated harassment on her way to work and requests discreet intervention; identity to remain hidden.',
  ],
  C018: [
    'A concerned neighbour reports suspected neglect of a minor and asks for a confidential welfare check; reporter identity must be protected.',
  ],
  C019: [
    'A welfare scheme application (pension/subsidy) has been pending for over two months with no disbursement or update.',
  ],
  C020: [
    'The zilla parishad school lacks functional toilets and the boundary wall is broken, raising safety concerns for students.',
  ],
  C021: [
    'The bus stop shelter is damaged and bus frequency on the route has dropped, leaving commuters stranded in the morning.',
  ],
  C022: [
    'Farmers in the area request an agricultural extension visit for crop advisory and timely input support this season.',
  ],
  C023: [
    'The irrigation canal feeding the fields is silted and broken at one stretch, cutting off water to several farms.',
  ],
  C024: [
    'Stray cattle on the main road are causing accidents and the area needs a veterinary / animal-control response.',
  ],
  C025: [
    'The fair-price ration shop is irregular in opening hours and has denied entitled grain to several card holders.',
  ],
  C026: [
    'A resident reports a direct threat to personal safety and seeks urgent, confidential intervention; identity must be protected.',
  ],
  C027: [
    'Heavy rain has caused localised flooding and storm damage in the low-lying lane; residents need emergency help.',
  ],
  C028: [
    'A complaint appears to have been routed to the wrong department and needs re-assignment to the correct one.',
  ],
  C029: [
    'A civic issue reported several times remains unresolved despite earlier assurances; resident requests escalation.',
  ],
  C030: [
    'A resident requests confidential access to a medical-service referral and asks that their identity be protected.',
  ],
}

const GENERIC_SUMMARY =
  'Residents have raised a civic concern in the area and request the responsible department to inspect and take corrective action promptly.'

function summaryFor(categoryId: string): string {
  const bank = SUMMARY_BANK[categoryId]
  if (bank && bank.length) return pick(bank)
  return GENERIC_SUMMARY
}

// --- ID helpers -------------------------------------------------------------

function grvId(n: number): string {
  return `GRV-2026-${String(n).padStart(6, '0')}`
}
function incId(n: number): string {
  return `INC-2026-${String(n).padStart(6, '0')}`
}
function anonToken(): string {
  return `ANON-${randInt(100, 999)}${String.fromCharCode(65 + randInt(0, 25))}`
}

// --- Status / privacy / priority distributions ------------------------------

const STATUS_WEIGHTS: [GrievanceStatus, number][] = [
  ['SUBMITTED', 0.3],
  ['IN_REVIEW', 0.26],
  ['RESOLVED', 0.3],
  ['DISPUTED', 0.07],
  ['CLOSED', 0.07],
]

function weightedStatus(): GrievanceStatus {
  const r = rand()
  let acc = 0
  for (const [s, w] of STATUS_WEIGHTS) {
    acc += w
    if (r <= acc) return s
  }
  return 'SUBMITTED'
}

function jitterPriority(base: Priority): Priority {
  const scale: Priority[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
  const i = scale.indexOf(base)
  if (chance(0.72)) return base
  const shift = chance(0.5) ? -1 : 1
  const j = Math.min(scale.length - 1, Math.max(0, i + shift))
  return scale[j]
}

// --- Audit trail builder ----------------------------------------------------

function buildAudit(
  g: Pick<
    Grievance,
    | 'grievance_id'
    | 'status'
    | 'submitted_at'
    | 'updated_at'
    | 'category_id'
    | 'responsible_department_id'
    | 'assigned_officer'
    | 'human_review'
    | 'resolution_text'
  >,
): AuditEntry[] {
  const entries: AuditEntry[] = []
  let seq = 0
  const at = (d: Date, actor: AuditEntry['actor'], action: string, detail: string, extra?: Partial<AuditEntry>) => {
    entries.push({
      id: `${g.grievance_id}-a${seq++}`,
      actor,
      action,
      detail,
      created_at: iso(d),
      ...extra,
    })
  }

  const submitted = new Date(g.submitted_at)
  const cat = getCategory(g.category_id)

  // 1. AI commits the grievance.
  at(submitted, 'AI_SYSTEM', 'grievance.committed', 'Intake draft validated, PII scrubbed and committed as a grievance.', {
    scrubbed_input: '[redacted-summary]',
    model_meta: {
      model: 'gemini-2.5-flash',
      category_id: g.category_id,
      routed_department: g.responsible_department_id,
      confidence: Number((0.72 + rand() * 0.26).toFixed(2)),
    },
  })

  // 2. AI routing / triage.
  at(new Date(submitted.getTime() + 1000 * 60 * randInt(1, 6)), 'AI_SYSTEM', 'grievance.routed', `Routed to ${departmentName(g.responsible_department_id)}.`, {
    model_meta: { department_id: g.responsible_department_id },
  })

  if (g.human_review || cat?.sensitive) {
    at(new Date(submitted.getTime() + 1000 * 60 * randInt(6, 12)), 'AI_SYSTEM', 'policy.human_review_required', 'Sensitive category — flagged for mandatory human review; auto-resolution disabled.')
  }

  const update = new Date(g.updated_at)

  if (g.status === 'IN_REVIEW' || g.status === 'RESOLVED' || g.status === 'CLOSED' || g.status === 'DISPUTED') {
    const reviewAt = new Date(submitted.getTime() + DAY * (0.3 + rand() * 1.5))
    at(reviewAt, 'officer', 'grievance.in_review', 'Officer picked up the case for review.')
    if (g.assigned_officer) {
      at(new Date(reviewAt.getTime() + 1000 * 60 * randInt(5, 90)), 'officer', 'assigned', `Assigned to ${g.assigned_officer}.`)
    }
  }

  if (g.status === 'RESOLVED' || g.status === 'CLOSED') {
    at(new Date(update.getTime() - 1000 * 60 * randInt(10, 240)), 'officer', 'grievance.resolved', g.resolution_text ? `Resolved: ${g.resolution_text}` : 'Marked as resolved after field action.')
  }
  if (g.status === 'DISPUTED') {
    at(update, 'officer', 'grievance.disputed', 'Citizen disputed the resolution; case reopened for re-verification.')
  }
  if (g.status === 'CLOSED') {
    at(update, 'officer', 'grievance.closed', 'Case closed after citizen confirmation.')
  }

  // Newest first.
  entries.sort((a, b) => +new Date(b.created_at) - +new Date(a.created_at))
  return entries
}

// --- Precedents builder (RAG-style similar past cases) ----------------------

function buildPrecedents(categoryId: string, taluka: string, selfId: string): Precedent[] {
  const n = randInt(2, 3)
  const out: Precedent[] = []
  const used = new Set<string>([selfId])
  for (let i = 0; i < n; i++) {
    let id = grvId(randInt(400, 998))
    while (used.has(id)) id = grvId(randInt(400, 998))
    used.add(id)
    const cat = getCategory(categoryId)
    out.push({
      grievance_id: id,
      similarity: Number((0.48 + rand() * 0.45).toFixed(2)),
      category_label: cat?.label ?? categoryId,
      taluka: chance(0.6) ? taluka : pickTalukaExcept(taluka),
      status: pick<GrievanceStatus>(['RESOLVED', 'RESOLVED', 'CLOSED', 'IN_REVIEW']),
      resolution_note: chance(0.7)
        ? 'Closed after the responsible department completed on-site corrective action and the citizen confirmed.'
        : undefined,
    })
  }
  out.sort((a, b) => b.similarity - a.similarity)
  return out
}

function pickTalukaExcept(t: string): string {
  let x = pick(TALUKAS)
  while (x === t) x = pick(TALUKAS)
  return x
}

// --- Main generator ---------------------------------------------------------

function buildGrievance(n: number): Grievance {
  const cat = pick(CATEGORIES)
  const taluka = pick(TALUKAS)
  const status = weightedStatus()
  const priority = jitterPriority(cat.default_priority)
  const sensitive = cat.sensitive
  const humanReview = sensitive || !cat.auto_resolution_allowed || (priority === 'CRITICAL' && chance(0.5))

  const privacy_mode: PrivacyMode = sensitive
    ? 'MASKED_RELAY'
    : chance(0.35)
      ? 'ANONYMOUS'
      : chance(0.5)
        ? 'MASKED_RELAY'
        : 'IDENTIFIED'

  // Open cases skew recent (realistic backlog + a lively 14-day trend);
  // resolved/closed/disputed cases can be older.
  const submittedDaysAgo =
    status === 'SUBMITTED'
      ? randInt(0, 8)
      : status === 'IN_REVIEW'
        ? randInt(1, 12)
        : randInt(2, 30)
  const submitted = daysAgo(submittedDaysAgo, randInt(0, 23))
  const resolvedOrClosed = status === 'RESOLVED' || status === 'CLOSED'
  const updatedOffsetDays = status === 'SUBMITTED' ? 0 : Math.min(submittedDaysAgo, randInt(1, 6))
  const updated = new Date(submitted.getTime() + updatedOffsetDays * DAY + randInt(1, 20) * 3_600_000)
  const updatedClamped = updated > NOW ? NOW : updated

  const assigned =
    status === 'IN_REVIEW' || resolvedOrClosed || status === 'DISPUTED'
      ? chance(0.82)
        ? pickOfficerForDept(cat.responsible_department_id)
        : null
      : chance(0.15)
        ? pickOfficerForDept(cat.responsible_department_id)
        : null

  // SLA window by priority; an open case past due counts as a breach. Windows
  // are generous so only a realistic handful of the oldest open cases breach.
  const slaWindowDays = priority === 'CRITICAL' ? 4 : priority === 'HIGH' ? 7 : priority === 'MEDIUM' ? 12 : 16
  const slaDue = new Date(submitted.getTime() + DAY * slaWindowDays)

  const resolution_text = resolvedOrClosed
    ? pick([
        'Field team inspected the site and completed the corrective work; citizen notified.',
        'Responsible department carried out repairs and verified completion on site.',
        'Issue addressed and confirmed resolved after follow-up inspection.',
      ])
    : null

  const base = {
    grievance_id: grvId(n),
    status,
    category_id: cat.category_id,
    category_label: cat.label,
    responsible_department_id: cat.responsible_department_id,
    department_name: departmentName(cat.responsible_department_id),
    priority,
    privacy_mode,
    broad_location_taluka: taluka,
    broad_location_locality: chance(0.4) ? null : `Ward ${randInt(1, 18)}`,
    scrubbed_summary: summaryFor(cat.category_id),
    sensitive,
    identity_hiding: cat.identity_hiding,
    human_review: humanReview,
    assigned_officer: assigned,
    anon_relay_token: privacy_mode === 'IDENTIFIED' ? null : anonToken(),
    sla_due_at: iso(slaDue),
    resolved_at: resolvedOrClosed ? iso(updatedClamped) : null,
    resolution_text,
    incident_id: null as string | null,
    langfuse_trace_url: chance(0.5)
      ? `https://langfuse.nivaran.internal/trace/${Math.random().toString(36).slice(2, 10)}`
      : null,
    submitted_at: iso(submitted),
    updated_at: iso(updatedClamped),
  }

  const audit = buildAudit(base)
  const precedents = buildPrecedents(cat.category_id, taluka, base.grievance_id)

  return { ...base, audit, precedents }
}

function pickOfficerForDept(_dept: string): string {
  return pick(OFFICERS)
}

// --- Build the dataset + incident clusters ----------------------------------

function generate(): { grievances: Grievance[]; incidents: Incident[] } {
  const COUNT = 52
  const grievances: Grievance[] = []
  for (let i = 1; i <= COUNT; i++) {
    grievances.push(buildGrievance(i))
  }

  // Cluster some grievances that share (category, taluka) into incidents.
  const incidents: Incident[] = []
  const byKey = new Map<string, Grievance[]>()
  for (const g of grievances) {
    const key = `${g.category_id}::${g.broad_location_taluka}`
    const arr = byKey.get(key) ?? []
    arr.push(g)
    byKey.set(key, arr)
  }

  let incCounter = 1
  for (const [key, members] of byKey) {
    if (members.length >= 2 && chance(0.85)) {
      const [categoryId, taluka] = key.split('::')
      const id = incId(incCounter++)
      const createdAt = members
        .map((m) => +new Date(m.submitted_at))
        .reduce((a, b) => Math.min(a, b), Infinity)
      const cat = getCategory(categoryId)
      for (const m of members) m.incident_id = id
      incidents.push({
        incident_id: id,
        category_id: categoryId,
        category_label: cat?.label ?? categoryId,
        taluka,
        size: members.length,
        member_ids: members.map((m) => m.grievance_id),
        created_at: iso(new Date(createdAt)),
      })
    }
  }

  // Force at least one 3+ member cluster for the demo if none emerged.
  if (!incidents.some((i) => i.size >= 3)) {
    const target = grievances.slice(0, 3)
    const id = incId(incCounter++)
    const cat = getCategory(target[0].category_id)
    for (const m of target) m.incident_id = id
    incidents.push({
      incident_id: id,
      category_id: target[0].category_id,
      category_label: cat?.label ?? target[0].category_id,
      taluka: target[0].broad_location_taluka,
      size: target.length,
      member_ids: target.map((m) => m.grievance_id),
      created_at: target[0].submitted_at,
    })
  }

  incidents.sort((a, b) => b.size - a.size || +new Date(b.created_at) - +new Date(a.created_at))
  grievances.sort((a, b) => +new Date(b.submitted_at) - +new Date(a.submitted_at))
  return { grievances, incidents }
}

const dataset = generate()

/** Deep-cloned so the live store owns a mutable copy (seed stays pristine). */
export function loadSeedGrievances(): Grievance[] {
  return structuredClone(dataset.grievances)
}
export function loadSeedIncidents(): Incident[] {
  return structuredClone(dataset.incidents)
}
