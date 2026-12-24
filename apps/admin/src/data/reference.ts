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

export const DEPARTMENTS: DepartmentMaster[] = [
  { department_id: 'D001', department_name: 'Public Works Department (PWD)', is_real_contact: true },
  { department_id: 'D002', department_name: 'Water Supply & Sewerage Board', is_real_contact: true },
  { department_id: 'D003', department_name: 'Solid Waste Management', is_real_contact: true },
  { department_id: 'D004', department_name: 'Stormwater & Drainage Cell', is_real_contact: true },
  { department_id: 'D005', department_name: 'Street Lighting Division', is_real_contact: true },
  { department_id: 'D006', department_name: 'Women & Child Safety Cell', is_real_contact: true },
  { department_id: 'D007', department_name: 'Electricity Board (MSEDCL)', is_real_contact: true },
  { department_id: 'D008', department_name: 'Public Health Department', is_real_contact: true },
  { department_id: 'D009', department_name: 'Animal Control Unit', is_real_contact: false },
  { department_id: 'D010', department_name: 'Town Planning & Building', is_real_contact: true },
  { department_id: 'D011', department_name: 'Encroachment Removal Cell', is_real_contact: true },
  { department_id: 'D012', department_name: 'Pollution Control Board', is_real_contact: true },
  { department_id: 'D013', department_name: 'Revenue Department', is_real_contact: true },
  { department_id: 'D014', department_name: 'Civil Registration (Births/Deaths)', is_real_contact: true },
  { department_id: 'D015', department_name: 'Food & Civil Supplies', is_real_contact: true },
  { department_id: 'D016', department_name: 'Education Department', is_real_contact: true },
  { department_id: 'D017', department_name: 'Health Services — PHC', is_real_contact: true },
  { department_id: 'D018', department_name: 'Social Justice Department', is_real_contact: true },
  { department_id: 'D019', department_name: 'Traffic Police', is_real_contact: true },
  { department_id: 'D020', department_name: 'General / Unassigned (fallback)', is_real_contact: false },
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

const RAW_CATEGORIES: RawCat[] = [
  { id: 'C001', category: 'Roads', subcategory: 'Potholes', dept: 'D001', priority: 'MEDIUM' },
  { id: 'C002', category: 'Roads', subcategory: 'Damaged footpath', dept: 'D001', priority: 'LOW' },
  { id: 'C003', category: 'Water Supply', subcategory: 'Pipeline leakage', dept: 'D002', priority: 'HIGH' },
  { id: 'C004', category: 'Water Supply', subcategory: 'Contaminated water', dept: 'D002', priority: 'CRITICAL' },
  { id: 'C005', category: 'Water Supply', subcategory: 'No water supply', dept: 'D002', priority: 'HIGH' },
  { id: 'C006', category: 'Sanitation', subcategory: 'Missed waste collection', dept: 'D003', priority: 'MEDIUM' },
  { id: 'C007', category: 'Sanitation', subcategory: 'Overflowing garbage bin', dept: 'D003', priority: 'MEDIUM' },
  { id: 'C008', category: 'Drainage', subcategory: 'Blocked / overflowing drain', dept: 'D004', priority: 'HIGH' },
  { id: 'C009', category: 'Street Lighting', subcategory: 'Streetlight not working', dept: 'D005', priority: 'MEDIUM' },
  { id: 'C010', category: 'Safety', subcategory: 'Domestic violence', dept: 'D006', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C011', category: 'Electricity', subcategory: 'Frequent power outage', dept: 'D007', priority: 'MEDIUM' },
  { id: 'C012', category: 'Electricity', subcategory: 'Exposed / hanging wires', dept: 'D007', priority: 'HIGH' },
  { id: 'C013', category: 'Public Health', subcategory: 'Mosquito breeding / stagnant water', dept: 'D008', priority: 'MEDIUM' },
  { id: 'C014', category: 'Public Health', subcategory: 'Stray animal menace', dept: 'D009', priority: 'LOW' },
  { id: 'C015', category: 'Urban Planning', subcategory: 'Illegal construction', dept: 'D010', priority: 'MEDIUM' },
  { id: 'C016', category: 'Urban Planning', subcategory: 'Encroachment on public land', dept: 'D011', priority: 'MEDIUM' },
  { id: 'C017', category: 'Safety', subcategory: 'Women safety', dept: 'D006', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C018', category: 'Safety', subcategory: 'Child safety / abuse', dept: 'D006', priority: 'CRITICAL', identityHiding: true, autoResolution: false },
  { id: 'C019', category: 'Environment', subcategory: 'Noise pollution', dept: 'D012', priority: 'LOW' },
  { id: 'C020', category: 'Environment', subcategory: 'Air pollution / open burning', dept: 'D012', priority: 'MEDIUM' },
  { id: 'C021', category: 'Revenue', subcategory: 'Property tax issue', dept: 'D013', priority: 'LOW' },
  { id: 'C022', category: 'Civic Records', subcategory: 'Birth/Death certificate delay', dept: 'D014', priority: 'LOW' },
  { id: 'C023', category: 'Welfare', subcategory: 'Ration card issue', dept: 'D015', priority: 'MEDIUM' },
  { id: 'C024', category: 'Education', subcategory: 'School infrastructure', dept: 'D016', priority: 'LOW' },
  { id: 'C025', category: 'Healthcare', subcategory: 'PHC understaffed / no medicine', dept: 'D017', priority: 'HIGH' },
  { id: 'C026', category: 'Social Justice', subcategory: 'Caste-based discrimination', dept: 'D018', priority: 'HIGH', identityHiding: true, autoResolution: false },
  { id: 'C027', category: 'Traffic', subcategory: 'Traffic signal malfunction', dept: 'D019', priority: 'MEDIUM' },
  { id: 'C028', category: 'Traffic', subcategory: 'Public transport shortage', dept: 'D019', priority: 'LOW' },
  { id: 'C029', category: 'Parks', subcategory: 'Park / garden maintenance', dept: 'D001', priority: 'LOW' },
  { id: 'C030', category: 'Governance', subcategory: 'Corruption / bribery complaint', dept: 'D018', priority: 'HIGH', identityHiding: true, autoResolution: false },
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
