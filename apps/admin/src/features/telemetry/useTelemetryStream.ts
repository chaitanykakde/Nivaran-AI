import { useEffect, useReducer, useState } from 'react'
import { API_BASE } from '../../lib/config'
import { emptyStore, reduceTelemetry } from './store'
import type { CaseContext, Recent, Snapshot, TelemetryEvent } from './types'

const endpoint = API_BASE + '/api/public/telemetry'
class ReadError extends Error {
  constructor(readonly status: number, readonly retryMs = 3000) {
    super(status === 404 || status === 403
      ? 'This reference has no public replay. For a protected case, use its ANON reference from Browse all published workflows.' : 'Grievance activity is temporarily unavailable. Retrying…')
  }
}
async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const request = new AbortController()
  const abort = () => request.abort()
  signal.addEventListener('abort', abort, { once: true })
  if (signal.aborted) abort()
  const timeout = window.setTimeout(abort, 15000)
  try {
    const response = await fetch(endpoint + path, { signal: request.signal, cache: 'no-store' })
    if (!response.ok) {
      const seconds = Number(response.headers.get('Retry-After'))
      throw new ReadError(response.status, Number.isFinite(seconds) && seconds > 0
        ? Math.min(60000, Math.max(3000, seconds * 1000)) : 3000)
    }
    return await response.json() as T
  } finally {
    window.clearTimeout(timeout)
    signal.removeEventListener('abort', abort)
  }
}

export const CASE_PAGE_SIZE = 10

export function readRecentPage(offset: number, signal: AbortSignal) {
  return read<Recent>(`/recent?limit=${CASE_PAGE_SIZE}&offset=${offset}`, signal)
}

export function useRecentCases(following: boolean, page = 0) {
  const [result, setResult] = useState<{ page: number; data: Recent }>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let pending = false
    const refresh = async () => {
      if (pending || controller.signal.aborted) return
      window.clearTimeout(timer)
      pending = true
      let delay = following ? 5000 : 10000
      try {
        const data = await readRecentPage(page * CASE_PAGE_SIZE, controller.signal)
        if (!controller.signal.aborted) { setResult({ page, data }); setError('') }
      } catch (failure) {
        if (!controller.signal.aborted) setError('Could not refresh published cases. Retrying…')
        if (failure instanceof ReadError) delay = Math.max(delay, failure.retryMs)
      } finally {
        pending = false
        if (!controller.signal.aborted) timer = window.setTimeout(refresh, delay)
      }
    }
    const refreshWhenVisible = () => { if (!document.hidden) void refresh() }
    void refresh()
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      controller.abort(); window.clearTimeout(timer)
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [following, page])
  return { recent: result?.page === page ? result.data : undefined, error }
}

export function useTelemetryStream(id: string) {
  const [store, dispatch] = useReducer(reduceTelemetry, emptyStore)
  const [connection, setConnection] = useState({ id: '', status: '', error: '' })
  const [attempt, retry] = useReducer(value => value + 1, 0)
  useEffect(() => {
    dispatch({ type: 'select', id })
    if (!id) return
    const controller = new AbortController()
    let stream: EventSource | undefined
    let timer: number | undefined
    let active = false
    let loaded = false
    let failures = 0
    let scopeVersion = 0
    let terminal = false
    const state = (status: string, error = '') => {
      if (!controller.signal.aborted) setConnection({ id, status, error })
    }
    const schedule = (delay: number) => {
      window.clearTimeout(timer)
      if (!controller.signal.aborted) timer = window.setTimeout(() => void hydrate(), delay)
    }
    const reset = () => {
      // An explicit scope reset can mean a privacy change: discard the old scope.
      scopeVersion += 1
      stream?.close(); dispatch({ type: 'clear', id }); loaded = false
      schedule(0)
    }
    const connect = (after: string) => {
      stream?.close()
      stream = new EventSource(endpoint + '/stream?id=' + encodeURIComponent(id) + '&after=' + after)
      stream.onopen = () => { state('Live'); failures = 0 }
      stream.onerror = () => {
        if (controller.signal.aborted || terminal) return
        // A transport close is not proof that publication was revoked. Recheck
        // access with a snapshot, retaining the last confirmed progress meanwhile.
        stream?.close(); state('Reconnecting'); schedule(3000)
      }
      stream.addEventListener('telemetry', event => {
        if (!controller.signal.aborted) {
          try { dispatch({ type: 'events', id, events: [JSON.parse(event.data) as TelemetryEvent] }) }
          catch { stream?.close(); state('Reconnecting'); schedule(3000) }
        }
      })
      stream.addEventListener('context', event => {
        if (!controller.signal.aborted) {
          try { dispatch({ type: 'context', id, context: JSON.parse(event.data) as CaseContext }) }
          catch { stream?.close(); state('Reconnecting'); schedule(3000) }
        }
      })
      stream.addEventListener('reset', reset)
      stream.addEventListener('revoked', () => {
        terminal = true; scopeVersion += 1
        stream?.close(); window.clearTimeout(timer)
        dispatch({ type: 'clear', id }); loaded = false
        state('Unavailable', 'This case is no longer published.')
      })
    }
    const hydrate = async () => {
      if (controller.signal.aborted || terminal) return
      if (active) { schedule(250); return }
      const version = scopeVersion
      active = true
      if (!loaded) state('Loading')
      try {
        const first = await read<Snapshot>('/' + encodeURIComponent(id), controller.signal)
        const combined = [...first.events]
        let next = first.next_cursor
        const seen = new Set<string>()
        while (next && BigInt(next) < BigInt(first.high_water)) {
          if (seen.has(next)) throw new Error('Repeated activity cursor')
          seen.add(next)
          const page = await read<Snapshot>('/' + encodeURIComponent(id) + '?after=' + next, controller.signal)
          combined.push(...page.events.filter(event => BigInt(event.event_id) <= BigInt(first.high_water)))
          next = page.next_cursor
        }
        if (controller.signal.aborted || terminal || version !== scopeVersion) return
        dispatch({ type: 'load', id, context: first.case, events: combined })
        loaded = true; failures = 0; state('Connecting'); connect(first.high_water)
        // Recover from silent/dropped SSE events and keep the recorded case state current.
        schedule(20000)
      } catch (failure) {
        if (controller.signal.aborted) return
        if (failure instanceof ReadError && [403, 404].includes(failure.status)) {
          terminal = true; scopeVersion += 1
          stream?.close(); window.clearTimeout(timer)
          dispatch({ type: 'clear', id }); loaded = false
          state('Unavailable', failure.message)
        } else if (failure instanceof ReadError && failure.status === 409) {
          reset()
        } else {
          failures += 1; state('Reconnecting', loaded ? '' : 'Grievance activity is temporarily unavailable. Retrying…')
          schedule(Math.max(failure instanceof ReadError ? failure.retryMs : 0, Math.min(30000, 3000 * failures)))
        }
      } finally { active = false }
    }
    const refreshWhenVisible = () => { if (!document.hidden) { stream?.close(); schedule(0) } }
    void hydrate()
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      controller.abort(); stream?.close(); window.clearTimeout(timer)
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [id, attempt])
  return {
    entry: store.selectedId === id ? store.eventsByGrievance[id] : undefined,
    status: connection.id === id ? connection.status : 'Loading',
    error: connection.id === id ? connection.error : '', retry,
  }
}
