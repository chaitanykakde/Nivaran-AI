// ---------------------------------------------------------------------------
// Reference-data provider — loads category / department / taluka masters from
// the public /api/reference/* endpoints and exposes id→name lookups so the UI
// can show real names instead of raw ids. Falls back to bundled masters if the
// network is unavailable, so labels still resolve offline.
// ---------------------------------------------------------------------------

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { getRefCategories, getRefDepartments, getRefTalukas } from './api'
import { CATEGORIES as SEED_CATEGORIES, DEPARTMENTS as SEED_DEPARTMENTS, TALUKAS } from '../data/reference'
import type { RefCategory, RefDepartment, RefTaluka } from './types'

interface ReferenceValue {
  categories: RefCategory[]
  departments: RefDepartment[]
  talukas: RefTaluka[]
  loaded: boolean
  catLabel: (id: string | null | undefined) => string
  catMeta: (id: string | null | undefined) => RefCategory | undefined
  deptName: (id: string | null | undefined) => string
  talukaName: (id: string | null | undefined) => string
}

const FALLBACK_CATEGORIES: RefCategory[] = SEED_CATEGORIES.map((c) => ({
  category_id: c.category_id,
  label: c.label,
  sensitive: c.sensitive,
  identity_hiding: c.identity_hiding,
  department_id: c.responsible_department_id,
}))

const FALLBACK_DEPARTMENTS: RefDepartment[] = SEED_DEPARTMENTS.map((d) => ({
  department_id: d.department_id,
  department_name: d.department_name,
}))

const Ctx = createContext<ReferenceValue | null>(null)

export function ReferenceProvider({ children }: { children: ReactNode }) {
  const [categories, setCategories] = useState<RefCategory[]>(FALLBACK_CATEGORIES)
  const [departments, setDepartments] = useState<RefDepartment[]>(FALLBACK_DEPARTMENTS)
  const [talukas, setTalukas] = useState<RefTaluka[]>(TALUKAS.map((name,index)=>({taluka_id:'T'+String(index+1).padStart(3,'0'),taluka_name:name})))
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    let alive = true
    Promise.allSettled([getRefCategories(), getRefDepartments(), getRefTalukas()]).then(
      ([cats, depts, taluks]) => {
        if (!alive) return
        if (cats.status === 'fulfilled' && cats.value.length) setCategories(cats.value)
        if (depts.status === 'fulfilled' && depts.value.length) setDepartments(depts.value)
        if (taluks.status === 'fulfilled' && taluks.value.length) setTalukas(taluks.value)
        setLoaded(true)
      },
    )
    return () => {
      alive = false
    }
  }, [])

  const value = useMemo<ReferenceValue>(() => {
    const catById = new Map(categories.map((c) => [c.category_id, c]))
    const deptById = new Map(departments.map((d) => [d.department_id, d]))
    const talukaById = new Map(talukas.map((t) => [t.taluka_id, t]))
    return {
      categories,
      departments,
      talukas,
      loaded,
      catMeta: (id) => (id ? catById.get(id) : undefined),
      catLabel: (id) => (id ? (catById.get(id)?.label ?? id) : '—'),
      deptName: (id) => (id ? (deptById.get(id)?.department_name ?? id) : '—'),
      talukaName: (id) => (id ? (talukaById.get(id)?.taluka_name ?? id) : '—'),
    }
  }, [categories, departments, talukas, loaded])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useReference(): ReferenceValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useReference must be used within ReferenceProvider')
  return v
}
