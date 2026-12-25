import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api, ApiError, setCitizenToken } from '../lib/api'
import type { CitizenAccount } from '../lib/types'

// Persisted across reloads so a login survives a refresh. The token is a
// short-lived (2h) citizen JWT; it is never logged and is cleared the moment
// the server reports it invalid/expired.
const TOKEN_KEY = 'nivaran.citizen.token'

function readToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

function writeToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* ignore */
  }
  setCitizenToken(token)
}

interface AuthValue {
  /** True once the initial token check has finished. */
  ready: boolean
  isAuthenticated: boolean
  user: CitizenAccount | null
  login: (email: string, password: string) => Promise<void>
  signup: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  /** Drop the local session (used when a request reports an expired token). */
  clearSession: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CitizenAccount | null>(null)
  const [ready, setReady] = useState(false)

  const clearSession = useCallback(() => {
    writeToken(null)
    setUser(null)
  }, [])

  // On boot: if a token is stored, adopt it and confirm it is still valid.
  useEffect(() => {
    const token = readToken()
    if (!token) {
      setReady(true)
      return
    }
    setCitizenToken(token)
    let cancelled = false
    api
      .me()
      .then((account) => {
        if (!cancelled) setUser(account)
      })
      .catch(() => {
        if (!cancelled) writeToken(null)
      })
      .finally(() => {
        if (!cancelled) setReady(true)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login({ email: email.trim().toLowerCase(), password })
    writeToken(res.token)
    try {
      setUser(await api.me())
    } catch {
      // Fall back to the login payload if /me momentarily fails.
      setUser({ citizen_id: res.citizen_id, email: res.email, is_verified: false })
    }
  }, [])

  const signup = useCallback(
    async (email: string, password: string) => {
      const addr = email.trim().toLowerCase()
      await api.signup({ email: addr, password })
      // Signup does not return a token — log in to obtain one.
      await login(addr, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await api.logout()
    } catch {
      // Stateless logout — clearing the token locally is sufficient.
    }
    clearSession()
  }, [clearSession])

  const value = useMemo<AuthValue>(
    () => ({
      ready,
      isAuthenticated: user !== null,
      user,
      login,
      signup,
      logout,
      clearSession,
    }),
    [ready, user, login, signup, logout, clearSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

/** True when an ApiError means "your session is no longer valid". */
export function isAuthExpired(err: unknown): boolean {
  return err instanceof ApiError && (err.status === 401 || err.status === 403)
}
