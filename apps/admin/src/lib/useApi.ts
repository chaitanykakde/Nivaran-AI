// ---------------------------------------------------------------------------
// Lightweight data-fetching hooks (no external query lib in deps).
//
// useAuthedQuery runs a token-bound fetcher, tracks loading/error, exposes a
// refetch, and bounces the session on a 401/403 (expired/invalid token).
// ---------------------------------------------------------------------------

import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from './auth'
import { isAuthError } from './api'
import { LIVE_EVENT } from './live'

interface QueryState<T> {
  data: T | undefined
  loading: boolean
  error: string | null
  refetch: () => void
}

export function useAuthedQuery<T>(
  key: string,
  fetcher: (token: string) => Promise<T>,
): QueryState<T> {
  const { session, onAuthError } = useAuth()
  const token = session?.token
  const [data, setData] = useState<T | undefined>(undefined)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [tick, setTick] = useState(0)
  const alive = useRef(true)

  const refetch = useCallback(() => setTick((n) => n + 1), [])

  useEffect(() => {
    window.addEventListener(LIVE_EVENT, refetch)
    return () => window.removeEventListener(LIVE_EVENT, refetch)
  }, [refetch])

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    if (!token) return
    setLoading(true)
    setError(null)
    fetcher(token)
      .then((res) => {
        if (!alive.current) return
        setData(res)
        setLoading(false)
      })
      .catch((e: unknown) => {
        if (!alive.current) return
        if (isAuthError(e)) {
          onAuthError()
          return
        }
        setError(e instanceof Error ? e.message : 'Request failed')
        setLoading(false)
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, key, tick])

  return { data, loading, error, refetch }
}
