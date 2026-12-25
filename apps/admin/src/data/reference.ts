// ---------------------------------------------------------------------------
// Reference masters (mirrors the hot-swappable CSV masters C001..C030 /
// D001..D020 and the taluka list). Used for filter dropdowns + labels.
// Backed by GET /api/admin/categories|departments|talukas in production.
//
// Policy locks (docs §6): categories marked sensitive OR identity_hiding OR
// auto_resolution_allowed=false ⇒ mandatory human review, never auto-close.
// Explicit sensitive set from the spec: C010, C017, C018, C026, C030.
// ---------------------------------------------------------------------------

import type {
  CategoryMaster,
  DepartmentMaster,
  Priority,
} from '../lib/types'

export const TALUKAS: string[] = [
  'Ardhapur',
  'Bhokar',
  'Biloli',
  'Degloor',
  'Dharmabad',
  'Hadgaon',
  'Himayatnagar',
  'Kandhar',
  'Kinwat',
  'Loha',
  'Mahur',
  'Mudkhed',
  'Mukhed',
  'Naigaon',
  'Nanded',
  'Umri',
]

// Department directory D001–D020 — matches packages/seed-data department_directory
// (synthetic demo routing entries; none is an official government contact).
export const DEPARTMENTS: DepartmentMaster[] = [
  { department_id: 'D001', department_name: 'Public Works Department', is_real_contact: false },
  { department_id: 'D002', department_name: 'Water Supply Department', is_real_contact: false },
  { department_id: 'D003', department_name: 'Sanitation Department', is_real_contact: false },
  { department_id: 'D004', department_name: 'Public Health Department', is_real_contact: false },
  { department_id: 'D005', department_name: 'Electricity Distribution Department', is_real_contact: false },
  { department_id: 'D006', department_name: 'Revenue Department', is_real_contact: false },
  { department_id: 'D007', department_name: 'Rural Development Department', is_real_contact: false },
  { department_id: 'D008', department_name: 'Municipal Administration', is_real_contact: false },
  { department_id: 'D009', department_name: 'Women and Child Development Department', is_real_contact: false },
  { department_id: 'D010', department_name: 'Social Justice Department', is_real_contact: false },
  { department_id: 'D011', department_name: 'Education Department', is_real_contact: false },
  { department_id: 'D012', department_name: 'Transport Department', is_real_contact: false },
  { department_id: 'D013', department_name: 'Agriculture Department', is_real_contact: false },
  { department_id: 'D014', department_name: 'Animal Husbandry Department', is_real_contact: false },
  { department_id: 'D015', department_name: 'Food and Civil Supplies Department', is_real_contact: false },
  { department_id: 'D016', department_name: 'Police / Public Safety Liaison', is_real_contact: false },
  { department_id: 'D017', department_name: 'District Women Support Cell', is_real_contact: false },
  { department_id: 'D018', department_name: 'District Child Protection Unit', is_real_contact: false },
  { department_id: 'D019', department_name: 'Disaster Management Cell', is_real_contact: false },
  { department_id: 'D020', department_name: 'District Grievance Coordination Cell', is_real_contact: false },
]

const SENSITIVE_CATEGORIES = new Set(['C010', 'C017', 'C018', 'C026', 'C030'])

interface RawCat {
  id: string
  category: string
  subcategory: string
  dept: string
  priority: Priority
  identityHiding?: boolean
  /** Explicit override; otherwise derived from sensitive. */
  autoResolution?: boolean
}

// Category master C001–C030 — matches packages/seed-data grievance_category_master
// (labels, responsible department, default priority, sensitivity). Keep in sync
// with the backend classifier + /api/reference/categories.
const RAW_CATEGORIES: RawCat[] = [
  { id: 'C001', category: 'Roads and Infrastructure', subcategory: 'Potholes / damaged roads', dept: 'D001', priority: 'HIGH' },
  { id: 'C002', category: 'Roads and Infrastructure', subcategory: 'Footpath / sidewalk damage', dept: 'D001', priority: 'MEDIUM' },
  { id: 'C003', category: 'Water Supply', subcategory: 'Pipeline leakage', dept: 'D002', priority: 'HIGH' },
  { id: 'C004', category: 'Water Supply', subcategory: 'Irregular water supply', dept: 'D002', priority: 'MEDIUM' },
  { id: 'C005', category: 'Water Supply', subcategory: 'Water quality concern', dept: 'D002', priority: 'HIGH' },
  { id: 'C006', category: 'Sanitation and Waste', subcategory: 'Missed waste collection', dept: 'D003', priority: 'MEDIUM' },
  { id: 'C007', category: 'Sanitation and Waste', subcategory: 'Open dumping / litter', dept: 'D003', priority: 'MEDIUM' },
  { id: 'C008', category: 'Drainage and Flooding', subcategory: 'Blocked drainage', dept: 'D003', priority: 'HIGH' },
  { id: 'C009', category: 'Street Lighting and Electricity', subcategory: 'Streetlight not working', dept: 'D005', priority: 'MEDIUM' },
  { id: 'C010', category: 'Street Lighting and Electricity', subcategory: 'Exposed wire / electrical hazard', dept: 'D005', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C011', category: 'Public Health Services', subcategory: 'Public health centre facility issue', dept: 'D004', priority: 'MEDIUM' },
  { id: 'C012', category: 'Public Health Services', subcategory: 'Unsafe public sanitation condition', dept: 'D004', priority: 'HIGH' },
  { id: 'C013', category: 'Revenue and Land Records', subcategory: 'Delayed certificate / record service', dept: 'D006', priority: 'LOW' },
  { id: 'C014', category: 'Revenue and Land Records', subcategory: 'Land record correction request', dept: 'D006', priority: 'MEDIUM' },
  { id: 'C015', category: 'Rural Civic Services', subcategory: 'Gram panchayat service issue', dept: 'D007', priority: 'MEDIUM' },
  { id: 'C016', category: 'Municipal Civic Services', subcategory: 'Public park / public space maintenance', dept: 'D008', priority: 'LOW' },
  { id: 'C017', category: 'Women and Child Welfare', subcategory: 'Women safety / harassment concern', dept: 'D017', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C018', category: 'Women and Child Welfare', subcategory: 'Child safety / protection concern', dept: 'D018', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C019', category: 'Social Welfare', subcategory: 'Welfare scheme application delay', dept: 'D010', priority: 'MEDIUM' },
  { id: 'C020', category: 'Education', subcategory: 'Government school infrastructure issue', dept: 'D011', priority: 'MEDIUM' },
  { id: 'C021', category: 'Transport', subcategory: 'Bus stop / public transport facility issue', dept: 'D012', priority: 'MEDIUM' },
  { id: 'C022', category: 'Agriculture', subcategory: 'Agricultural extension service request', dept: 'D013', priority: 'MEDIUM' },
  { id: 'C023', category: 'Agriculture', subcategory: 'Irrigation support / canal maintenance', dept: 'D013', priority: 'HIGH' },
  { id: 'C024', category: 'Animal Husbandry', subcategory: 'Veterinary service access issue', dept: 'D014', priority: 'MEDIUM' },
  { id: 'C025', category: 'Food and Civil Supplies', subcategory: 'Ration shop service grievance', dept: 'D015', priority: 'MEDIUM' },
  { id: 'C026', category: 'Public Safety', subcategory: 'Threat / immediate public safety concern', dept: 'D016', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C027', category: 'Disaster Management', subcategory: 'Localised flooding / storm damage', dept: 'D019', priority: 'CRITICAL' },
  { id: 'C028', category: 'District Coordination', subcategory: 'Complaint routed to wrong department', dept: 'D020', priority: 'LOW' },
  { id: 'C029', category: 'District Coordination', subcategory: 'Repeated unresolved civic issue', dept: 'D020', priority: 'HIGH' },
  { id: 'C030', category: 'Public Health Services', subcategory: 'Confidential medical-service access concern', dept: 'D004', priority: 'HIGH', identityHiding: true, autoResolution: false },
]

export const CATEGORIES: CategoryMaster[] = RAW_CATEGORIES.map((c) => {
  const sensitive = SENSITIVE_CATEGORIES.has(c.id)
  return {
    category_id: c.id,
    category: c.category,
    subcategory: c.subcategory,
    label: `${c.category} — ${c.subcategory}`,
    sensitive,
    identity_hiding: c.identityHiding ?? sensitive,
    auto_resolution_allowed: c.autoResolution ?? !sensitive,
    default_priority: c.priority,
    responsible_department_id: c.dept,
  }
})

// --- Lookup helpers ---------------------------------------------------------

const CATEGORY_BY_ID = new Map(CATEGORIES.map((c) => [c.category_id, c]))
const DEPARTMENT_BY_ID = new Map(DEPARTMENTS.map((d) => [d.department_id, d]))

export function getCategory(id: string): CategoryMaster | undefined {
  return CATEGORY_BY_ID.get(id)
}
export function getDepartment(id: string): DepartmentMaster | undefined {
  return DEPARTMENT_BY_ID.get(id)
}
export function categoryLabel(id: string): string {
  return CATEGORY_BY_ID.get(id)?.label ?? id
}
export function departmentName(id: string): string {
  return DEPARTMENT_BY_ID.get(id)?.department_name ?? id
}

/**
 * The live officer API does not return an urgency/priority on list rows, but the
 * category master (closed C001..C030 set) defines a deterministic default
 * priority. We derive the displayed priority from the case's category.
 */
export function categoryPriority(id: string | null | undefined): Priority {
  return (id && CATEGORY_BY_ID.get(id)?.default_priority) || 'MEDIUM'
}

/** Pool of synthetic officer handles for the "assign" flow. */
export const OFFICERS: string[] = [
  'r.kulkarni@pwd.nmc.gov.in',
  's.deshmukh@water.nmc.gov.in',
  'a.pawar@swm.nmc.gov.in',
  'm.jadhav@drainage.nmc.gov.in',
  'p.shaikh@lighting.nmc.gov.in',
  'v.rathod@wcsc.nmc.gov.in',
  'k.more@mseb.nmc.gov.in',
  'n.gaikwad@health.nmc.gov.in',
  't.chavan@planning.nmc.gov.in',
  'd.suryawanshi@traffic.nmc.gov.in',
]
