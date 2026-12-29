import { useEffect, useReducer, useState } from 'react'
import { API_BASE } from '../../lib/config'
import { emptyStore, reduceTelemetry } from './store'
import type { CaseContext, Recent, Snapshot, TelemetryEvent } from './types'

const endpoint = API_BASE + '/api/public/telemetry'

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(endpoint + path, { signal, cache: 'no-store' })
  if (!response.ok) throw new Error(response.status === 404
    ? 'This case is unavailable for public replay.' : 'Telemetry is temporarily unavailable.')
  return response.json() as Promise<T>
}

export function useRecentCases(following: boolean) {
  const [recent, setRecent] = useState<Recent>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    let pending = false
    const refresh = async () => {
      if (pending || controller.signal.aborted) return
      window.clearTimeout(timer)
      pending = true
      try {
        const data = await read<Recent>('/recent?limit=500', controller.signal)
        if (!controller.signal.aborted) {
          setRecent(data)
          setError('')
        }
      } catch {
        if (!controller.signal.aborted) setError('Could not refresh published cases. Retrying…')
      } finally {
        pending = false
        if (!controller.signal.aborted) timer = window.setTimeout(refresh, following ? 2500 : 5000)
      }
    }
    const refreshWhenVisible = () => { if (!document.hidden) void refresh() }
    void refresh()
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [following])
  return { recent, error }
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
    let watchdog: number | undefined
    const state = (status: string, error = '') => {
      if (!controller.signal.aborted) setConnection({ id, status, error })
    }
    const reload = () => {
      stream?.close()
      dispatch({ type: 'clear', id })
      retry()
    }
    const hydrate = async () => {
      state('Loading')
      try {
        const first = await read<Snapshot>('/' + encodeURIComponent(id), controller.signal)
        const combined = [...first.events]
        let next = first.next_cursor
        while (next && BigInt(next) < BigInt(first.high_water)) {
          const page = await read<Snapshot>(
            '/' + encodeURIComponent(id) + '?after=' + next, controller.signal)
          combined.push(...page.events.filter(event => BigInt(event.event_id) <= BigInt(first.high_water)))
          next = page.next_cursor
        }
        if (controller.signal.aborted) return
        dispatch({ type: 'load', id, context: first.case, events: combined })
        state('Connecting')
        stream = new EventSource(endpoint + '/stream?id=' + encodeURIComponent(id) + '&after=' + first.high_water)
        stream.onopen = () => {
          window.clearTimeout(watchdog)
          state('Live')
        }
        stream.onerror = () => {
          state('Reconnecting')
          window.clearTimeout(watchdog)
          if (stream?.readyState === EventSource.CLOSED) {
            dispatch({ type: 'clear', id })
            state('Unavailable', 'The public stream ended. Reload to check current access.')
          } else {
            watchdog = window.setTimeout(reload, 10000)
          }
        }
        stream.addEventListener('telemetry', event => {
          if (!controller.signal.aborted) {
            dispatch({ type: 'events', id, events: [JSON.parse(event.data) as TelemetryEvent] })
          }
        })
        stream.addEventListener('context', event => {
          if (!controller.signal.aborted) {
            dispatch({ type: 'context', id, context: JSON.parse(event.data) as CaseContext })
          }
        })
        stream.addEventListener('reset', reload)
        stream.addEventListener('revoked', () => {
          stream?.close()
          dispatch({ type: 'clear', id })
          state('Unavailable', 'This case is no longer published.')
        })
      } catch (error) {
        state('Unavailable', error instanceof Error ? error.message : 'Unable to load telemetry.')
      }
    }
    void hydrate()
    return () => { controller.abort(); stream?.close(); window.clearTimeout(watchdog) }
  }, [id, attempt])

  return {
    entry: store.selectedId === id ? store.eventsByGrievance[id] : undefined,
    status: connection.id === id ? connection.status : 'Loading',
    error: connection.id === id ? connection.error : '',
    retry,
  }
}
