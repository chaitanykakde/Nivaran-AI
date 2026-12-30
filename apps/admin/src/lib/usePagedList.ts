import { useEffect, useRef, useState } from 'react'
import { useAuth } from './auth'
import { isAuthError } from './api'
import { LIVE_EVENT } from './live'

export const LIST_PAGE_SIZE = 10

export function usePagedList<T, M>(
  query: string,
  load: (token: string, offset: number) => Promise<{ rows: T[]; total: number; meta: M }>,
  id: (row: T) => string,
  live = false,
) {
  const { session, onAuthError } = useAuth()
  const key = JSON.stringify([session?.token, query])
  const loadRef = useRef(load)
  const idRef = useRef(id)
  loadRef.current = load
  idRef.current = id
  const version = useRef(0)
  const busy = useRef(false)
  const [state, setState] = useState<{
    key: string; rows: T[]; total: number; offset: number; meta?: M; loading: boolean; error?: string
  }>()
  const current = state?.key === key ? state : undefined

  async function fetchPage(offset: number) {
    if (!session || busy.current) return
    busy.current = true
    const requestVersion = ++version.current
    setState(previous => ({
      ...(previous?.key === key ? previous : { key, rows: [], total: 0, offset: 0 }),
      loading: true, error: undefined,
    }))
    try {
      const result = await loadRef.current(session.token, offset)
      if (requestVersion !== version.current) return
      setState(previous => {
        const rows = new Map<string, T>()
        if (offset && previous?.key === key) {
          for (const row of previous.rows) rows.set(idRef.current(row), row)
        }
        for (const row of result.rows) rows.set(idRef.current(row), row)
        return { key, rows: [...rows.values()], total: result.total, meta: result.meta,
          offset: result.rows.length ? offset + result.rows.length : result.total, loading: false }
      })
    } catch (error) {
      if (requestVersion !== version.current) return
      if (isAuthError(error)) onAuthError()
      setState(previous => previous?.key === key ? { ...previous, loading: false,
        error: error instanceof Error ? error.message : 'Could not load results' } : previous)
    } finally {
      if (requestVersion === version.current) busy.current = false
    }
  }

  useEffect(() => {
    busy.current = false
    void fetchPage(0)
    return () => { version.current++ }
  }, [key])

  const expanded = (current?.offset ?? 0) > LIST_PAGE_SIZE
  useEffect(() => {
    if (expanded) return
    const refreshVisible = () => { if (!document.hidden) void fetchPage(0) }
    const timer = live ? window.setInterval(refreshVisible, 10000) : undefined
    window.addEventListener(LIVE_EVENT, refreshVisible)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener(LIVE_EVENT, refreshVisible)
    }
  }, [key, live, expanded])

  return {
    ...current, rows: current?.rows ?? [], loading: current?.loading ?? true,
    refresh: () => void fetchPage(0),
    more: current && current.offset < current.total ? () => void fetchPage(current.offset) : undefined,
  }
}
