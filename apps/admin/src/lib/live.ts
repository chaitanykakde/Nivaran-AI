// ---------------------------------------------------------------------------
// Live updates — one server-sent-event stream per signed-in console.
//
// EventSource cannot send an Authorization header, so the stream is read with
// fetch() instead of putting the officer token in a URL. The server only says
// "something in your scope changed"; every open query then refetches itself.
// ---------------------------------------------------------------------------

import { useEffect } from 'react'
import { API_BASE } from './config'

export const LIVE_EVENT = 'nivaran:changed'
const RETRY_MS = 5000

export function useLiveUpdates(token: string | undefined) {
  useEffect(() => {
    if (!token) return
    const ctrl = new AbortController()
    let pendingWhileHidden = false

    const notify = () => {
      if (document.hidden) pendingWhileHidden = true
      else window.dispatchEvent(new Event(LIVE_EVENT))
    }
    const onVisible = () => {
      if (document.hidden || !pendingWhileHidden) return
      pendingWhileHidden = false
      window.dispatchEvent(new Event(LIVE_EVENT))
    }
    document.addEventListener('visibilitychange', onVisible)

    const listen = async () => {
      while (!ctrl.signal.aborted) {
        try {
          const res = await fetch(`${API_BASE}/api/officer/events`, {
            headers: { Authorization: `Bearer ${token}`, Accept: 'text/event-stream' },
            signal: ctrl.signal,
          })
          if (res.status === 401 || res.status === 403) return // the next query handles sign-out
          const reader = res.ok ? res.body?.getReader() : undefined
          const decoder = new TextDecoder()
          let buffer = ''
          while (reader) {
            const { value, done } = await reader.read()
            if (done) break
            buffer += decoder.decode(value, { stream: true })
            const frames = buffer.split('\n\n')
            buffer = frames.pop() ?? ''
            if (frames.some((f) => f.startsWith('event: change'))) notify()
          }
        } catch {
          if (ctrl.signal.aborted) return
        }
        await new Promise((resolve) => setTimeout(resolve, RETRY_MS))
      }
    }
    void listen()

    return () => {
      ctrl.abort()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [token])
}
