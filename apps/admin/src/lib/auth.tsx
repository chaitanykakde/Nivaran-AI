// ---------------------------------------------------------------------------
// Auth context — holds the officer session (bearer token + role/scope).
//
// On load the console AUTO-AUTHENTICATES with a configured demo officer account
// so the live data shows immediately with no manual login gating the test URL.
// A manual login screen stays available as a fallback / to switch accounts.
// The token is kept in React state and mirrored to sessionStorage so a reload
// keeps the session without a round-trip.
// ---------------------------------------------------------------------------

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { login as apiLogin } from './api'
import { AUTO_LOGIN, DEMO_OFFICER } from './config'
import type { Session } from './types'

const STORAGE_KEY = 'nivaran-officer-session'

type Status = 'booting' | 'authed' | 'anon'

interface AuthValue {
  session: Session | null
  status: Status
  /** Error from the last auto/manual login attempt, if any. */
  loginError: string | null
  isSuperAdmin: boolean
  isReadOnly: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
  /** Call when an API returns 401/403 — clears the session. */
  onAuthError: () => void
}

const Ctx = createContext<AuthValue | null>(null)

function loadStored(): Session | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw ? (JSON.parse(raw) as Session) : null
  } catch {
    return null
  }
}

function store(session: Session | null) {
  try {
    if (session) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session))
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    /* ignore */
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(loadStored)
  const [status, setStatus] = useState<Status>(() => (loadStored() ? 'authed' : 'booting'))
  const [loginError, setLoginError] = useState<string | null>(null)
  const booted = useRef(false)

  const apply = useCallback((s: Session | null) => {
    store(s)
    setSession(s)
    setStatus(s ? 'authed' : 'anon')
  }, [])

  const login = useCallback(
    async (username: string, password: string) => {
      setLoginError(null)
      const res = await apiLogin(username, password)
      apply({
        token: res.token,
        role: res.role,
        department_id: res.department_id,
        taluka_scope: res.taluka_scope,
        username: res.username,
      })
    },
    [apply],
  )

  const logout = useCallback(() => {
    apply(null)
    setLoginError(null)
  }, [apply])

  const onAuthError = useCallback(() => {
    apply(null)
  }, [apply])

  // Auto-login once on first mount if there is no stored session.
  useEffect(() => {
    if (booted.current) return
    booted.current = true
    if (session) {
      setStatus('authed')
      return
    }
    if (!AUTO_LOGIN) {
      setStatus('anon')
      return
    }
    let cancelled = false
    setStatus('booting')
    login(DEMO_OFFICER.username, DEMO_OFFICER.password)
      .catch((e: unknown) => {
        if (cancelled) return
        setLoginError(e instanceof Error ? e.message : 'Auto sign-in failed')
        setStatus('anon')
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const value = useMemo<AuthValue>(
    () => ({
      session,
      status,
      loginError,
      isSuperAdmin: !!session?.role.startsWith('SUPER_ADMIN'),
      isReadOnly: session?.role === 'SUPER_ADMIN_READONLY',
      login,
      logout,
      onAuthError,
    }),
    [session, status, loginError, login, logout, onAuthError],
  )

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth must be used within AuthProvider')
  return v
}
